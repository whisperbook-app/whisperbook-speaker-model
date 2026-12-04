// wb_htp_ranker: v3 on the phone's HTP, in-process, with the residual stream on the CPU in fp32
// (compress/htp_branches.py has the design and the same arithmetic in PyTorch).
//
//   wb_htp_ranker [--model DIR] [--qnn DIR] [--out FILE] [--threads N] [--buckets 1024,1536]
//                 [--profile] [--no-shared-spill] [--dump DIR] [--perf burst|none] scene.bin...
//
// --model DIR   manifest.txt, emb.f32, norms.f32, heads.onnx and branches_T<T>.bin (one context per bucket,
//               22 attention and 22 MLP graphs each, W8A16, uint16 I/O)
// --qnn DIR     QAIRT 2.44's libQnnHtp.so and libQnnSystem.so (dlopened; the skel is found through ADSP_LIBRARY_PATH)
// --out FILE    the logits: per scene, u32 name length, name, u32 rows, u32 cols, float32 [rows, cols]
// --profile     QNN basic profiling: the HTP's own time per graph call, to separate the per-call overhead
// --dump DIR    the residual stream after each layer of the first scene, h00.f32 ... [T, 768]
// --perf        burst (default): zimage-phone's timing protocol, DCVS off and maximum corners; none: no vote
//
// Per scene (bench/export_scenes.py's WBRS format, the tensors of compress/onnx_ranker.py's graph):
//   CPU   h = emb_norm(emb[ids]), padded with [PAD] to the bucket T
//   per layer i:
//   CPU   x = attn_norm_i(h) (none in layer 0), quantised to the graph input's uint16 encoding
//   HTP   o = attn_i(x, key_bias | local_bias)
//   CPU   h += dequantised o; m = mlp_norm_i(h), quantised
//   HTP   mo = mlp_i(m)          (layers 7, 11, 15: two outputs, the 762 ordinary and the 6 massive channels)
//   CPU   h += dequantised mo
//   CPU   heads.onnx (ONNX Runtime, the app's libonnxruntime.so, fp32) on h[:n]: final norm, pooling, heads
// Prints one line per scene and a summary with VmHWM and MemAvailable.
//
// Nothing from the QAIRT SDK is linked or copied: its headers are compiled against, its libraries are loaded at run
// time from --qnn, and they stay in /data/local/tmp.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <arm_neon.h>

#include "HTP/QnnHtpDevice.h"
#include "HTP/QnnHtpPerfInfrastructure.h"
#include "HTP/QnnHtpContext.h"
#include "HTP/QnnHtpProfile.h"
#include "HTP/QnnHtpSystemContext.h"
#include "QnnInterface.h"
#include "QnnMem.h"
#include "QnnProfile.h"
#include "System/QnnSystemInterface.h"
#include "onnxruntime_c_api.h"

#define MAXL 32
#define MAXB 4
#define MAXG 64
#define ORT_API_VER 28

__attribute__((noreturn)) static void die(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    fprintf(stderr, "error: ");
    vfprintf(stderr, fmt, ap);
    fprintf(stderr, "\n");
    va_end(ap);
    exit(1);
}

static double now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static long proc_kb(const char *file, const char *key) {
    FILE *f = fopen(file, "r");
    char line[256];
    long kb = -1;
    size_t n = strlen(key);
    if (!f) return -1;
    while (fgets(line, sizeof line, f))
        if (strncmp(line, key, n) == 0 && line[n] == ':') { kb = strtol(line + n + 1, NULL, 10); break; }
    fclose(f);
    return kb;
}

static void *map_file(const char *path, size_t *size) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    struct stat st;
    if (fd < 0) die("%s: %s", path, strerror(errno));
    if (fstat(fd, &st) || st.st_size <= 0) die("%s: empty or unreadable", path);
    void *p = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (p == MAP_FAILED) die("%s: mmap: %s", path, strerror(errno));
    *size = (size_t)st.st_size;
    return p;
}

// ---- the manifest (compress/htp_branches.py export) ----

static struct {
    int hidden, vocab, layers, pad_id, window, nbuckets, buckets[MAXB], local[MAXL], attn_norm[MAXL];
    int split[MAXL], nmassive, massive[16], main_idx[1024], nmain;
    float eps, mask;
} M;

static int read_ints(char *s, int *out, int max) {
    int n = 0;
    for (char *t = strtok(s, " \n"); t && n < max; t = strtok(NULL, " \n")) out[n++] = atoi(t);
    return n;
}

static void load_manifest(const char *dir) {
    char path[512], line[1024];
    snprintf(path, sizeof path, "%s/manifest.txt", dir);
    FILE *f = fopen(path, "r");
    if (!f) die("%s: %s", path, strerror(errno));
    int split[MAXL], nsplit = 0;
    while (fgets(line, sizeof line, f)) {
        char key[32];
        int at = 0;
        if (sscanf(line, "%31s %n", key, &at) != 1) continue;
        char *rest = line + at;
        if (!strcmp(key, "hidden")) M.hidden = atoi(rest);
        else if (!strcmp(key, "vocab")) M.vocab = atoi(rest);
        else if (!strcmp(key, "layers")) M.layers = atoi(rest);
        else if (!strcmp(key, "pad_id")) M.pad_id = atoi(rest);
        else if (!strcmp(key, "eps")) M.eps = strtof(rest, NULL);
        else if (!strcmp(key, "mask")) M.mask = strtof(rest, NULL);
        else if (!strcmp(key, "window")) M.window = atoi(rest);
        else if (!strcmp(key, "buckets")) M.nbuckets = read_ints(rest, M.buckets, MAXB);
        else if (!strcmp(key, "local")) read_ints(rest, M.local, MAXL);
        else if (!strcmp(key, "attn_norm")) read_ints(rest, M.attn_norm, MAXL);
        else if (!strcmp(key, "split")) nsplit = read_ints(rest, split, MAXL);
        else if (!strcmp(key, "massive")) M.nmassive = read_ints(rest, M.massive, 16);
    }
    fclose(f);
    if (M.hidden <= 0 || M.hidden > 1024 || M.layers <= 0 || M.layers > MAXL || !M.nbuckets)
        die("%s: incomplete manifest", path);
    for (int i = 0; i < nsplit; i++) {
        if (split[i] < 0 || split[i] >= M.layers || split[i] >= MAXL)
            die("%s: invalid split layer index %d (layers=%d)", path, split[i], M.layers);
        M.split[split[i]] = 1;
    }
    int is_massive[1024] = {0};
    for (int i = 0; i < M.nmassive; i++) {
        if (M.massive[i] < 0 || M.massive[i] >= M.hidden || M.massive[i] >= 1024)
            die("%s: invalid massive channel index %d (hidden=%d)", path, M.massive[i], M.hidden);
        is_massive[M.massive[i]] = 1;
    }
    for (int c = 0; c < M.hidden; c++)
        if (!is_massive[c]) M.main_idx[M.nmain++] = c;
}

// ---- QNN ----

static QNN_INTERFACE_VER_TYPE qnn;
static QNN_SYSTEM_INTERFACE_VER_TYPE qsys;
static Qnn_LogHandle_t qlog;
static Qnn_BackendHandle_t backend;
static Qnn_DeviceHandle_t device;
static void *(*rpc_alloc)(int, uint32_t, int);
static int (*rpc_to_fd)(void *);

static void qcheck(Qnn_ErrorHandle_t e, const char *what) {
    if (e != QNN_SUCCESS) die("%s: QNN error %llu (code %u)", what, (unsigned long long)e, (unsigned)QNN_GET_ERROR_CODE(e));
}

static void qnn_log(const char *fmt, QnnLog_Level_t level, uint64_t ts, va_list args) {
    (void)ts;
    fprintf(stderr, "qnn <%s> ", level == QNN_LOG_LEVEL_ERROR ? "E" : level == QNN_LOG_LEVEL_WARN ? "W" : "I");
    vfprintf(stderr, fmt, args);
    if (fmt[0] && fmt[strlen(fmt) - 1] != '\n') fputc('\n', stderr);
}

static void *open_lib(const char *dir, const char *name) {
    char path[512];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    void *h = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!h) die("cannot load %s: %s", path, dlerror());
    return h;
}

static void qnn_open(const char *dir, int burst) {
    void *lib = open_lib(dir, "libQnnHtp.so"), *sys = open_lib(dir, "libQnnSystem.so");
    Qnn_ErrorHandle_t (*providers)(const QnnInterface_t ***, uint32_t *) =
        (Qnn_ErrorHandle_t(*)(const QnnInterface_t ***, uint32_t *))dlsym(lib, "QnnInterface_getProviders");
    Qnn_ErrorHandle_t (*sys_providers)(const QnnSystemInterface_t ***, uint32_t *) =
        (Qnn_ErrorHandle_t(*)(const QnnSystemInterface_t ***, uint32_t *))dlsym(sys, "QnnSystemInterface_getProviders");
    if (!providers || !sys_providers) die("QNN libraries without their interface providers");
    const QnnInterface_t **p = NULL;
    const QnnSystemInterface_t **sp = NULL;
    uint32_t n = 0, found = 0;
    qcheck(providers(&p, &n), "QnnInterface_getProviders");
    for (uint32_t i = 0; i < n && !found; i++)
        if (p[i]->apiVersion.coreApiVersion.major == QNN_API_VERSION_MAJOR &&
            p[i]->apiVersion.coreApiVersion.minor >= QNN_API_VERSION_MINOR) {
            qnn = p[i]->QNN_INTERFACE_VER_NAME;
            found = 1;
            printf("QNN HTP backend: API %u.%u.%u\n", p[i]->apiVersion.coreApiVersion.major,
                   p[i]->apiVersion.coreApiVersion.minor, p[i]->apiVersion.coreApiVersion.patch);
        }
    if (!found) die("libQnnHtp.so has no interface for QNN API %d.%d", QNN_API_VERSION_MAJOR, QNN_API_VERSION_MINOR);
    found = 0;
    qcheck(sys_providers(&sp, &n), "QnnSystemInterface_getProviders");
    for (uint32_t i = 0; i < n && !found; i++)
        if (sp[i]->systemApiVersion.major == QNN_SYSTEM_API_VERSION_MAJOR &&
            sp[i]->systemApiVersion.minor >= QNN_SYSTEM_API_VERSION_MINOR) {
            qsys = sp[i]->QNN_SYSTEM_INTERFACE_VER_NAME;
            found = 1;
        }
    if (!found) die("libQnnSystem.so has no compatible interface");
    if (qnn.logCreate(qnn_log, QNN_LOG_LEVEL_WARN, &qlog) != QNN_SUCCESS) qlog = NULL;
    qcheck(qnn.backendCreate(qlog, NULL, &backend), "backendCreate");
    qcheck(qnn.deviceCreate(qlog, NULL, &device), "deviceCreate");

    void *rpc = dlopen("libcdsprpc.so", RTLD_NOW | RTLD_LOCAL);
    if (!rpc) die("cannot load libcdsprpc.so: %s", dlerror());
    rpc_alloc = (void *(*)(int, uint32_t, int))dlsym(rpc, "rpcmem_alloc");
    rpc_to_fd = (int (*)(void *))dlsym(rpc, "rpcmem_to_fd");
    if (!rpc_alloc || !rpc_to_fd) die("libcdsprpc.so has no rpcmem_alloc / rpcmem_to_fd");

    if (!burst) return;
    // zimage-phone's burst vote (what qnn-net-run --perf_profile burst sets): DCVS off, performance mode, both voltage
    // corners at their maximum, sleep latency 40 us, RPC control latency 100 us, maximum RPC polling.
    QnnDevice_Infrastructure_t infra = NULL;
    qcheck(qnn.deviceGetInfrastructure(&infra), "deviceGetInfrastructure");
    QnnHtpDevice_Infrastructure_t *htp = (QnnHtpDevice_Infrastructure_t *)infra;
    if (htp->infraType != QNN_HTP_DEVICE_INFRASTRUCTURE_TYPE_PERF) die("unexpected HTP infrastructure type");
    QnnHtpDevice_PerfInfrastructure_t perf = htp->perfInfra;
    uint32_t id = 0;
    qcheck(perf.createPowerConfigId(0, 0, &id), "createPowerConfigId");
    QnnHtpPerfInfrastructure_PowerConfig_t dcvs;
    memset(&dcvs, 0, sizeof dcvs);
    dcvs.option = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIGOPTION_DCVS_V3;
    dcvs.dcvsV3Config.contextId = id;
    dcvs.dcvsV3Config.setDcvsEnable = 1;
    dcvs.dcvsV3Config.dcvsEnable = 0;
    dcvs.dcvsV3Config.powerMode = QNN_HTP_PERF_INFRASTRUCTURE_POWERMODE_PERFORMANCE_MODE;
    dcvs.dcvsV3Config.setSleepLatency = 1;
    dcvs.dcvsV3Config.sleepLatency = 40;
    dcvs.dcvsV3Config.setBusParams = 1;
    dcvs.dcvsV3Config.busVoltageCornerMin = dcvs.dcvsV3Config.busVoltageCornerTarget =
        dcvs.dcvsV3Config.busVoltageCornerMax = DCVS_VOLTAGE_VCORNER_MAX_VOLTAGE_CORNER;
    dcvs.dcvsV3Config.setCoreParams = 1;
    dcvs.dcvsV3Config.coreVoltageCornerMin = dcvs.dcvsV3Config.coreVoltageCornerTarget =
        dcvs.dcvsV3Config.coreVoltageCornerMax = DCVS_VOLTAGE_VCORNER_MAX_VOLTAGE_CORNER;
    QnnHtpPerfInfrastructure_PowerConfig_t lat, poll;
    memset(&lat, 0, sizeof lat);
    memset(&poll, 0, sizeof poll);
    lat.option = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIGOPTION_RPC_CONTROL_LATENCY;
    lat.rpcControlLatencyConfig = 100;
    poll.option = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIGOPTION_RPC_POLLING_TIME;
    poll.rpcPollingTimeConfig = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIG_MAX_RPC_POLLING_TIME;
    const QnnHtpPerfInfrastructure_PowerConfig_t *c1[] = {&dcvs, NULL}, *c2[] = {&lat, &poll, NULL};
    qcheck(perf.setPowerConfig(id, c1), "setPowerConfig (DCVS)");
    qcheck(perf.setPowerConfig(id, c2), "setPowerConfig (RPC)");
}

typedef struct {  // one shared-memory buffer the DSP maps (rpcmem), used by every graph of a bucket
    void *data;
    size_t bytes;
    float scale;  // the encoding the buffer's codes are in (bias buffers: refilled when a graph's differs)
    int32_t offset;
    int valid;
} Buf;

enum { BX, BO, BOMAIN, BOMASSIVE, BKB, BLB, NBUF };  // x/m inputs, outputs, split outputs, key and local bias

typedef struct {
    char name[96];
    Qnn_Tensor_t t;
    uint32_t dims[4], rank;
    float scale;
    int32_t offset;
    size_t count;
} IO;

typedef struct {
    char name[96];
    Qnn_GraphHandle_t h;
    uint32_t nin, nout;
    IO in[2], out[2];
} Graph;

#define MAXC 8
typedef struct {  // one context binary: a whole bucket, or a part of it (branches_T<T>_p<k>.bin)
    char path[512];
    void *bin;
    size_t bin_size;
    Qnn_ContextHandle_t ctx;
    uint32_t ngraphs;
    Graph g[MAXG];
    Buf buf[NBUF];            // this context's own I/O buffers (one registration each: see bind)
    Qnn_MemHandle_t h[NBUF];
} Ctx;

typedef struct {
    int T, nctx;
    Ctx c[MAXC];
    Graph *attn[MAXL], *mlp[MAXL];
    Ctx *actx[MAXL], *mctx[MAXL];  // the context holding each layer's attention and MLP graph
} Bucket;

static void own_tensor(IO *io, const Qnn_Tensor_t *src, const char *where) {
    const char *name;
    Qnn_DataType_t dt;
    const Qnn_QuantizeParams_t *q;
    uint32_t rank;
    const uint32_t *dims;
    io->t = *src;
    if (src->version == QNN_TENSOR_VERSION_1) {
        name = src->v1.name, dt = src->v1.dataType, q = &src->v1.quantizeParams, rank = src->v1.rank, dims = src->v1.dimensions;
    } else if (src->version == QNN_TENSOR_VERSION_2) {
        name = src->v2.name, dt = src->v2.dataType, q = &src->v2.quantizeParams, rank = src->v2.rank, dims = src->v2.dimensions;
    } else {
        die("%s: tensor version %u", where, (unsigned)src->version);
    }
    snprintf(io->name, sizeof io->name, "%s", name ? name : "");
    if (dt != QNN_DATATYPE_UFIXED_POINT_16) die("%s tensor %s: data type 0x%x, expected uint16", where, io->name, dt);
    if (q->encodingDefinition != QNN_DEFINITION_DEFINED || q->quantizationEncoding != QNN_QUANTIZATION_ENCODING_SCALE_OFFSET)
        die("%s tensor %s: not a per-tensor scale/offset encoding", where, io->name);
    io->scale = q->scaleOffsetEncoding.scale;
    io->offset = q->scaleOffsetEncoding.offset;
    if (rank > 4) die("%s tensor %s: rank %u", where, io->name, rank);
    io->rank = rank;
    io->count = 1;
    for (uint32_t d = 0; d < rank; d++) io->dims[d] = dims[d], io->count *= dims[d];
    if (io->t.version == QNN_TENSOR_VERSION_1) {
        io->t.v1.name = io->name;
        io->t.v1.dimensions = io->dims;
    } else {
        io->t.v2.name = io->name;
        io->t.v2.dimensions = io->dims;
        io->t.v2.isDynamicDimensions = NULL;
        io->t.v2.sparseParams = (Qnn_SparseParams_t)QNN_SPARSE_PARAMS_INIT;
    }
}

static uint64_t max_spill_fill;  // the largest spill-fill buffer of any graph loaded (bytes)

// The HTP's per-graph blob info (QnnSystemContext_GraphInfoV3_t.graphBlobInfo): a V1 record first, with the graph's
// spill-fill buffer size.
static void note_blob(const void *blob, uint32_t size) {
    if (!blob || size < sizeof(QnnHtpSystemContext_GraphBlobInfo_t)) return;
    const QnnHtpSystemContext_GraphBlobInfo_t *bi = blob;
    if (bi->version == QNN_SYSTEM_CONTEXT_HTP_GRAPH_INFO_BLOB_VERSION_V1 &&
        bi->contextBinaryGraphBlobInfoV1.spillFillBufferSize > max_spill_fill)
        max_spill_fill = bi->contextBinaryGraphBlobInfoV1.spillFillBufferSize;
}

static void read_graph_info(Ctx *b, const char *name, uint32_t nin, const Qnn_Tensor_t *in, uint32_t nout,
                            const Qnn_Tensor_t *out) {
    if (b->ngraphs == MAXG) die("too many graphs in %s", b->path);
    Graph *g = &b->g[b->ngraphs++];
    snprintf(g->name, sizeof g->name, "%s", name);
    if (nin > 2 || nout > 2) die("graph %s: %u inputs, %u outputs", name, nin, nout);
    g->nin = nin, g->nout = nout;
    for (uint32_t i = 0; i < nin; i++) own_tensor(&g->in[i], &in[i], name);
    for (uint32_t i = 0; i < nout; i++) own_tensor(&g->out[i], &out[i], name);
}

static IO *io_named(Graph *g, int input, const char *name) {
    IO *v = input ? g->in : g->out;
    uint32_t n = input ? g->nin : g->nout;
    for (uint32_t i = 0; i < n; i++)
        if (!strcmp(v[i].name, name)) return &v[i];
    return NULL;
}

static void point(IO *io, Qnn_MemHandle_t h) {
    if (io->t.version == QNN_TENSOR_VERSION_1) {
        io->t.v1.memType = QNN_TENSORMEMTYPE_MEMHANDLE;
        io->t.v1.memHandle = h;
    } else {
        io->t.v2.memType = QNN_TENSORMEMTYPE_MEMHANDLE;
        io->t.v2.memHandle = h;
    }
}

// Context c's buffer `kind`, allocated on first use (rpcmem), registered with c for tensors like `like`, and the tensor
// pointed at it. Each buffer is registered with one context only; a bucket split in parts has a set per part.
static void bind(Ctx *c, int kind, IO *like) {
    Buf *buf = &c->buf[kind];
    if (!buf->data) {
        buf->bytes = like->count * sizeof(uint16_t);
        buf->data = rpc_alloc(25 /* RPCMEM_HEAP_ID_SYSTEM */, 1 /* RPCMEM_DEFAULT_FLAGS */, (int)buf->bytes);
        if (!buf->data) die("rpcmem_alloc of %zu bytes failed", buf->bytes);
    }
    if (like->count * sizeof(uint16_t) != buf->bytes) die("%s: tensor %s does not fit its buffer", c->path, like->name);
    if (!c->h[kind]) {
        Qnn_MemDescriptor_t d = QNN_MEM_DESCRIPTOR_INIT;
        d.memShape.numDim = like->rank;
        d.memShape.dimSize = like->dims;
        d.dataType = QNN_DATATYPE_UFIXED_POINT_16;
        d.memType = QNN_MEM_TYPE_ION;
        d.ionInfo.fd = rpc_to_fd(buf->data);
        qcheck(qnn.memRegister(c->ctx, &d, 1, &c->h[kind]), "memRegister");
    }
    point(like, c->h[kind]);
}

static void load_ctx(Ctx *b) {
    const char *path = b->path;
    b->bin = map_file(path, &b->bin_size);
    QnnSystemContext_Handle_t sys = NULL;
    const QnnSystemContext_BinaryInfo_t *bi = NULL;
    Qnn_ContextBinarySize_t bsz = 0;
    qcheck(qsys.systemContextCreate(&sys), "systemContextCreate");
    qcheck(qsys.systemContextGetBinaryInfo(sys, b->bin, b->bin_size, &bi, &bsz), "systemContextGetBinaryInfo");
    uint32_t n = 0;
    const QnnSystemContext_GraphInfo_t *gs = NULL;
    if (bi->version == QNN_SYSTEM_CONTEXT_BINARY_INFO_VERSION_1) n = bi->contextBinaryInfoV1.numGraphs, gs = bi->contextBinaryInfoV1.graphs;
    else if (bi->version == QNN_SYSTEM_CONTEXT_BINARY_INFO_VERSION_2) n = bi->contextBinaryInfoV2.numGraphs, gs = bi->contextBinaryInfoV2.graphs;
    else if (bi->version == QNN_SYSTEM_CONTEXT_BINARY_INFO_VERSION_3) n = bi->contextBinaryInfoV3.numGraphs, gs = bi->contextBinaryInfoV3.graphs;
    else die("%s: binary info version %u", path, (unsigned)bi->version);
    for (uint32_t i = 0; i < n; i++) {
        const QnnSystemContext_GraphInfo_t *g = &gs[i];
        if (g->version == QNN_SYSTEM_CONTEXT_GRAPH_INFO_VERSION_1)
            read_graph_info(b, g->graphInfoV1.graphName, g->graphInfoV1.numGraphInputs, g->graphInfoV1.graphInputs,
                            g->graphInfoV1.numGraphOutputs, g->graphInfoV1.graphOutputs);
        else if (g->version == QNN_SYSTEM_CONTEXT_GRAPH_INFO_VERSION_2)
            read_graph_info(b, g->graphInfoV2.graphName, g->graphInfoV2.numGraphInputs, g->graphInfoV2.graphInputs,
                            g->graphInfoV2.numGraphOutputs, g->graphInfoV2.graphOutputs);
        else if (g->version == QNN_SYSTEM_CONTEXT_GRAPH_INFO_VERSION_3) {
            read_graph_info(b, g->graphInfoV3.graphName, g->graphInfoV3.numGraphInputs, g->graphInfoV3.graphInputs,
                            g->graphInfoV3.numGraphOutputs, g->graphInfoV3.graphOutputs);
            note_blob(g->graphInfoV3.graphBlobInfo, g->graphInfoV3.graphBlobInfoSize);
        }
        else die("%s: graph info version %u", path, (unsigned)g->version);
    }
    qsys.systemContextFree(sys);  // the tensors were copied; names and dims point at our own storage
}

// A bucket's context binaries: branches_T<T>.bin, or its parts branches_T<T>_p0.bin, _p1.bin, ...
static void load_bucket(Bucket *b, const char *dir, int T) {
    b->T = T;
    snprintf(b->c[0].path, sizeof b->c[0].path, "%s/branches_T%d.bin", dir, T);
    if (access(b->c[0].path, R_OK) == 0) {
        b->nctx = 1;
    } else {
        for (b->nctx = 0; b->nctx < MAXC; b->nctx++) {
            snprintf(b->c[b->nctx].path, sizeof b->c[0].path, "%s/branches_T%d_p%d.bin", dir, T, b->nctx);
            if (access(b->c[b->nctx].path, R_OK) != 0) break;
        }
        if (!b->nctx) die("%s/branches_T%d.bin: no such context binary, nor parts _p0, _p1, ...", dir, T);
    }
    for (int k = 0; k < b->nctx; k++) load_ctx(&b->c[k]);
}

// The bucket's QNN context. With `group` (spill-fill sharing on), every context joins one group whose single
// spill-fill buffer, the largest any graph needs, serves all graphs: they run one at a time. Without it, QNN gives
// each graph its own buffer (QnnHtpContext.h, QNN_HTP_CONTEXT_CONFIG_OPTION_REGISTER_MULTI_CONTEXTS).
static Qnn_ContextHandle_t group_first;  // the spill-fill group's first context (freed last)

static void create_bucket(Bucket *b, int group) {
    const int T = b->T;
    for (int k = 0; k < b->nctx; k++) {
        Ctx *c = &b->c[k];
        QnnHtpContext_CustomConfig_t cc = QNN_HTP_CONTEXT_CUSTOM_CONFIG_INIT;
        cc.option = QNN_HTP_CONTEXT_CONFIG_OPTION_REGISTER_MULTI_CONTEXTS;
        cc.groupRegistration.firstGroupHandle = group_first;
        cc.groupRegistration.maxSpillFillBuffer = max_spill_fill;
        QnnContext_Config_t cfg = QNN_CONTEXT_CONFIG_INIT;
        cfg.option = QNN_CONTEXT_CONFIG_OPTION_CUSTOM;
        cfg.customConfig = &cc;
        const QnnContext_Config_t *cfgs[] = {&cfg, NULL};
        qcheck(qnn.contextCreateFromBinary(backend, device, group ? cfgs : NULL, c->bin, c->bin_size, &c->ctx, NULL),
               c->path);
        if (group && !group_first) group_first = c->ctx;
        munmap(c->bin, c->bin_size);  // QNN keeps its own copy of the context
        c->bin = NULL;
        for (uint32_t i = 0; i < c->ngraphs; i++) {
            Graph *g = &c->g[i];
            char kind[8];
            int layer = -1, t = 0;
            qcheck(qnn.graphRetrieve(c->ctx, g->name, &g->h), g->name);
            if (sscanf(g->name, "%4[a-z]%d_T%d", kind, &layer, &t) != 3 || t != T || layer < 0 || layer >= M.layers)
                die("%s: unexpected graph %s", c->path, g->name);
            if (!strcmp(kind, "attn")) b->attn[layer] = g;
            else if (!strcmp(kind, "mlp")) b->mlp[layer] = g;
            else die("%s: unexpected graph %s", c->path, g->name);
        }
    }
    for (int i = 0; i < M.layers; i++) {
        if (!b->attn[i] || !b->mlp[i]) die("bucket %d: layer %d is missing a graph", T, i);
        Ctx *ca = NULL, *cm = NULL;  // the contexts holding layer i's graphs
        for (int k = 0; k < b->nctx; k++) {
            if (b->attn[i] >= b->c[k].g && b->attn[i] < b->c[k].g + MAXG) ca = &b->c[k];
            if (b->mlp[i] >= b->c[k].g && b->mlp[i] < b->c[k].g + MAXG) cm = &b->c[k];
        }
        IO *x = io_named(b->attn[i], 1, "x"), *o = io_named(b->attn[i], 0, "o");
        IO *bias = io_named(b->attn[i], 1, M.local[i] ? "local_bias" : "key_bias");
        IO *m = io_named(b->mlp[i], 1, "m"), *mo = io_named(b->mlp[i], 0, "mo");
        IO *mm = io_named(b->mlp[i], 0, "mo_massive");
        if (!x || !o || !bias || !m || !mo || (M.split[i] && !mm))
            die("bucket %d: layer %d graphs lack the expected inputs or outputs", T, i);
        if (x->count != (size_t)T * M.hidden || m->count != x->count || o->count != x->count)
            die("bucket %d: layer %d: unexpected shapes", T, i);
        if (M.split[i] && (mo->count != (size_t)T * M.nmain || mm->count != (size_t)T * M.nmassive))
            die("bucket %d: layer %d: unexpected split shapes", T, i);
        b->actx[i] = ca, b->mctx[i] = cm;
        bind(ca, BX, x), bind(ca, BO, o), bind(ca, M.local[i] ? BLB : BKB, bias);
        bind(cm, BX, m);
        if (M.split[i]) bind(cm, BOMAIN, mo), bind(cm, BOMASSIVE, mm);
        else bind(cm, BO, mo);
    }
}

// ---- CPU side: NEON, row by row (hidden size a multiple of 16), OpenMP over rows ----

static inline uint16_t quant(float v, float scale, float off) {
    float q = nearbyintf(v / scale) - off;  // real = scale * (q + offset)
    q = !(q > 0.f) ? 0.f : q;
    return (uint16_t)(q > 65535.f ? 65535.f : q);
}

// Mean and 1/std of one row, two passes in float32 (as torch's LayerNorm).
static inline void row_stats(const float *r, int d, float *mean, float *rstd) {
    float32x4_t a0 = vdupq_n_f32(0), a1 = a0, a2 = a0, a3 = a0;
    for (int c = 0; c < d; c += 16) {
        a0 = vaddq_f32(a0, vld1q_f32(r + c)), a1 = vaddq_f32(a1, vld1q_f32(r + c + 4));
        a2 = vaddq_f32(a2, vld1q_f32(r + c + 8)), a3 = vaddq_f32(a3, vld1q_f32(r + c + 12));
    }
    const float m = vaddvq_f32(vaddq_f32(vaddq_f32(a0, a1), vaddq_f32(a2, a3))) / d;
    const float32x4_t vm = vdupq_n_f32(m);
    a0 = a1 = a2 = a3 = vdupq_n_f32(0);
    for (int c = 0; c < d; c += 16) {
        float32x4_t z0 = vsubq_f32(vld1q_f32(r + c), vm), z1 = vsubq_f32(vld1q_f32(r + c + 4), vm);
        float32x4_t z2 = vsubq_f32(vld1q_f32(r + c + 8), vm), z3 = vsubq_f32(vld1q_f32(r + c + 12), vm);
        a0 = vfmaq_f32(a0, z0, z0), a1 = vfmaq_f32(a1, z1, z1), a2 = vfmaq_f32(a2, z2, z2), a3 = vfmaq_f32(a3, z3, z3);
    }
    *mean = m;
    *rstd = 1.0f / sqrtf(vaddvq_f32(vaddq_f32(vaddq_f32(a0, a1), vaddq_f32(a2, a3))) / d + M.eps);
}

// o = uint16 codes of norm(r) (w NULL: of r itself) in the encoding (scale, offset): round(y / scale) - offset,
// ties to even, saturated to [0, 65535].
static inline void row_quant(const float *r, const float *w, uint16_t *o, int d, float scale, float off) {
    float mean = 0, rstd = 1;
    if (w) row_stats(r, d, &mean, &rstd);
    const float32x4_t vm = vdupq_n_f32(mean), vr = vdupq_n_f32(rstd), vi = vdupq_n_f32(1.0f / scale),
                      vo = vdupq_n_f32(off);
    for (int c = 0; c < d; c += 8) {
        float32x4_t y0 = vld1q_f32(r + c), y1 = vld1q_f32(r + c + 4);
        if (w) {
            y0 = vmulq_f32(vmulq_f32(vsubq_f32(y0, vm), vr), vld1q_f32(w + c));
            y1 = vmulq_f32(vmulq_f32(vsubq_f32(y1, vm), vr), vld1q_f32(w + c + 4));
        }
        int32x4_t i0 = vcvtnq_s32_f32(vsubq_f32(vmulq_f32(y0, vi), vo));
        int32x4_t i1 = vcvtnq_s32_f32(vsubq_f32(vmulq_f32(y1, vi), vo));
        vst1q_u16(o + c, vcombine_u16(vqmovun_s32(i0), vqmovun_s32(i1)));
    }
}

// r[c] += scale * (q[c] + offset) over a contiguous row of `width` (a multiple of 8).
static inline void row_add(float *r, const uint16_t *q, int width, float scale, float off) {
    const float32x4_t vs = vdupq_n_f32(scale), vo = vdupq_n_f32(off);
    for (int c = 0; c < width; c += 8) {
        uint16x8_t u = vld1q_u16(q + c);
        float32x4_t a = vaddq_f32(vcvtq_f32_u32(vmovl_u16(vget_low_u16(u))), vo);
        float32x4_t b = vaddq_f32(vcvtq_f32_u32(vmovl_u16(vget_high_u16(u))), vo);
        vst1q_f32(r + c, vfmaq_f32(vld1q_f32(r + c), a, vs));
        vst1q_f32(r + c + 4, vfmaq_f32(vld1q_f32(r + c + 4), b, vs));
    }
}

typedef struct {  // a graph's output to add into the residual stream: codes [T, width], scattered by idx if set
    const uint16_t *q;
    int width;
    const int *idx;
    const IO *io;
} Add;

// The CPU's step between two HTP calls, one pass per row: h += every output in `adds`; then, if `next` is set, the
// next graph's input, norm(h) with weight w (w NULL: h itself), quantised into xq.
static void cpu_step(float *h, int T, const Add *adds, int nadds, const float *w, const IO *next, uint16_t *xq) {
    const int d = M.hidden;
#pragma omp parallel for schedule(static)
    for (int t = 0; t < T; t++) {
        float *r = h + (size_t)t * d;
        for (int k = 0; k < nadds; k++) {
            const Add *a = &adds[k];
            const uint16_t *q = a->q + (size_t)t * a->width;
            const float scale = a->io->scale, off = (float)a->io->offset;
            if (!a->idx) row_add(r, q, a->width, scale, off);
            else for (int j = 0; j < a->width; j++) r[a->idx[j]] += scale * ((float)q[j] + off);
        }
        if (next) row_quant(r, w, xq + (size_t)t * d, d, next->scale, (float)next->offset);
    }
}

static void norm_inplace(float *h, const float *w, int T) {
    const int d = M.hidden;
#pragma omp parallel for schedule(static)
    for (int t = 0; t < T; t++) {
        float *r = h + (size_t)t * d, mean, rstd;
        row_stats(r, d, &mean, &rstd);
        for (int c = 0; c < d; c++) r[c] = (r[c] - mean) * rstd * w[c];
    }
}

static void fill_bias(Buf *buf, const IO *io, int T, int n, int local) {
    if (buf->valid && buf->scale == io->scale && buf->offset == io->offset) return;
    const uint16_t zero = quant(0.f, io->scale, (float)io->offset), mask = quant(M.mask, io->scale, (float)io->offset);
    uint16_t *q = buf->data;
    if (!local) {
        for (int k = 0; k < T; k++) q[k] = k < n ? zero : mask;
    } else {
#pragma omp parallel for schedule(static)
        for (int i = 0; i < T; i++)
            for (int k = 0; k < T; k++) q[(size_t)i * T + k] = (k < n && abs(i - k) <= M.window) ? zero : mask;
    }
    buf->scale = io->scale, buf->offset = io->offset, buf->valid = 1;
}

// ---- scenes (bench/android/ranker_bench.c's format) ----

#define MAXT 8
typedef struct {
    char name[64];
    uint32_t type, rank;
    int64_t dims[4];
    void *data;
    size_t bytes;
} Tensor;

typedef struct {
    uint32_t lines, count;
    Tensor t[MAXT];
} Scene;

static void read_exact(FILE *f, void *p, size_t n, const char *path) {
    if (fread(p, 1, n, f) != n) die("%s is truncated", path);
}

static void load_scene(const char *path, Scene *s) {
    FILE *f = fopen(path, "rb");
    char magic[4];
    uint32_t version;
    if (!f) die("%s: %s", path, strerror(errno));
    read_exact(f, magic, 4, path);
    read_exact(f, &version, 4, path);
    if (memcmp(magic, "WBRS", 4) || version != 1) die("%s is not a scene file", path);
    read_exact(f, &s->lines, 4, path);
    read_exact(f, &s->count, 4, path);
    if (s->count > MAXT) die("%s has too many tensors", path);
    for (uint32_t i = 0; i < s->count; i++) {
        Tensor *t = &s->t[i];
        uint32_t len;
        size_t elems = 1;
        read_exact(f, &len, 4, path);
        if (len >= sizeof t->name) die("%s: tensor name too long", path);
        read_exact(f, t->name, len, path);
        t->name[len] = 0;
        read_exact(f, &t->type, 4, path);
        read_exact(f, &t->rank, 4, path);
        if (t->rank > 4) die("%s: rank > 4", path);
        read_exact(f, t->dims, 8 * t->rank, path);
        for (uint32_t d = 0; d < t->rank; d++) elems *= (size_t)t->dims[d];
        t->bytes = elems * (t->type == 7 ? 8 : 4);
        t->data = malloc(t->bytes ? t->bytes : 1);
        read_exact(f, t->data, t->bytes, path);
    }
    fclose(f);
}

static Tensor *scene_tensor(Scene *s, const char *name) {
    for (uint32_t i = 0; i < s->count; i++)
        if (!strcmp(s->t[i].name, name)) return &s->t[i];
    return NULL;
}

// ---- profiling: the HTP's own time for the calls since the profile was created ----

typedef struct {
    double accel_us, host_rpc_us, htp_rpc_us, execute_us;
    long calls;
} Prof;

static int prof_debug;

// After one graphExecute: the HTP reports each call as top-level events (the handle holds the latest call's only):
// 400 QNN (execute) time, 3001 RPC (execute) time, 3002 QNN accelerator (execute) time, 3004 Accelerator (execute)
// time, 3012 Accelerator (execute excluding wait) time, all in microseconds.
static void prof_collect(Qnn_ProfileHandle_t ph, Prof *p) {
    const QnnProfile_EventId_t *ev = NULL;
    uint32_t n = 0;
    if (qnn.profileGetEvents(ph, &ev, &n) != QNN_SUCCESS) return;
    for (uint32_t i = 0; i < n; i++) {
        QnnProfile_EventData_t d = QNN_PROFILE_EVENT_DATA_INIT;
        if (qnn.profileGetEventData(ev[i], &d) != QNN_SUCCESS) continue;
        if (prof_debug > 0) printf("profile event %u/%u: type %u unit %u value %llu %s\n", i, n, (unsigned)d.type,
                                   (unsigned)d.unit, (unsigned long long)d.value, d.identifier ? d.identifier : "");
        if (d.type == QNN_PROFILE_EVENTTYPE_EXECUTE) p->execute_us += (double)d.value, p->calls++;
        else if (d.type == QNN_HTP_PROFILE_EVENTTYPE_GRAPH_EXECUTE_ACCEL_TIME_MICROSEC) p->accel_us += (double)d.value;
        else if (d.type == QNN_HTP_PROFILE_EVENTTYPE_GRAPH_EXECUTE_HOST_RPC_TIME_MICROSEC) p->host_rpc_us += (double)d.value;
        else if (d.type == QNN_HTP_PROFILE_EVENTTYPE_GRAPH_EXECUTE_HTP_RPC_TIME_MICROSEC) p->htp_rpc_us += (double)d.value;
    }
    if (prof_debug > 0) prof_debug--;
}

static int cmp_double(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static void write_f32(const char *dir, const char *name, const float *p, size_t n) {
    char path[512];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "wb");
    if (!f || fwrite(p, sizeof *p, n, f) != n) die("%s: cannot write", path);
    fclose(f);
}

static const OrtApi *ort;
static void ocheck(OrtStatus *s, const char *what) {
    if (s) die("%s: %s", what, ort->GetErrorMessage(s));
}

static void usage(const char *argv0) {
    fprintf(stderr, "usage: %s [--model DIR] [--qnn DIR] [--out FILE] [--threads N] [--buckets LIST] [--profile] [--no-shared-spill] "
                    "[--dump DIR] [--perf burst|none] scene.bin...\n", argv0);
    exit(2);
}

int main(int argc, char **argv) {
    const char *model = ".", *qdir = ".", *out_path = "logits.bin", *dump = NULL, *only = NULL;
    int threads = 4, profile = 0, burst = 1, first = 0, share_spill = 1;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--model") && i + 1 < argc) model = argv[++i];
        else if (!strcmp(argv[i], "--qnn") && i + 1 < argc) qdir = argv[++i];
        else if (!strcmp(argv[i], "--out") && i + 1 < argc) out_path = argv[++i];
        else if (!strcmp(argv[i], "--threads") && i + 1 < argc) threads = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--buckets") && i + 1 < argc) only = argv[++i];
        else if (!strcmp(argv[i], "--dump") && i + 1 < argc) dump = argv[++i];
        else if (!strcmp(argv[i], "--perf") && i + 1 < argc) burst = strcmp(argv[++i], "none") != 0;
        else if (!strcmp(argv[i], "--profile")) profile = 1;
        else if (!strcmp(argv[i], "--no-shared-spill")) share_spill = 0;
        else if (argv[i][0] == '-') usage(argv[0]);
        else { first = i; break; }
    }
    if (!first) usage(argv[0]);
    const int nscenes = argc - first;
    long avail0 = proc_kb("/proc/meminfo", "MemAvailable"), rss0 = proc_kb("/proc/self/status", "VmRSS");
    load_manifest(model);
    const int d = M.hidden;

    // CPU weights: the embedding table stays a read-only mapping (only the looked-up rows are paged in).
    char path[512];
    size_t sz;
    snprintf(path, sizeof path, "%s/emb.f32", model);
    const float *emb = map_file(path, &sz);
    if (sz != (size_t)M.vocab * d * 4) die("%s: %zu bytes, expected %d x %d floats", path, sz, M.vocab, d);
    snprintf(path, sizeof path, "%s/norms.f32", model);
    const float *norms = map_file(path, &sz);
    if (sz != (size_t)(1 + 2 * M.layers) * d * 4) die("%s: unexpected size", path);

    double t0 = now_ms();
    qnn_open(qdir, burst);
    Bucket *buckets = calloc((size_t)M.nbuckets, sizeof *buckets);
    int loaded[MAXB] = {0};
    for (int k = 0; k < M.nbuckets; k++) {
        char want[16];
        snprintf(want, sizeof want, "%d", M.buckets[k]);
        if (only && !strstr(only, want)) continue;
        load_bucket(&buckets[k], model, M.buckets[k]);
        loaded[k] = 1;
    }
    for (int k = 0; k < M.nbuckets; k++) {
        if (!loaded[k]) continue;
        double tb = now_ms();
        create_bucket(&buckets[k], share_spill);
        printf("loaded bucket %d: %d context binaries in %.0f ms; MemAvailable %ld kB\n", M.buckets[k],
               buckets[k].nctx, now_ms() - tb, proc_kb("/proc/meminfo", "MemAvailable"));
    }
    printf("spill-fill: largest per graph %.1f MB, %s\n", max_spill_fill / 1048576.0,
           share_spill ? "one buffer shared by every graph (one group)" : "one buffer per graph (QNN's default)");
    double qnn_ms = now_ms() - t0;

    ort = OrtGetApiBase()->GetApi(ORT_API_VER);
    if (!ort) die("this ONNX Runtime does not offer C API %d", ORT_API_VER);
    OrtEnv *env;
    OrtSessionOptions *so;
    OrtSession *heads;
    OrtMemoryInfo *mem;
    ocheck(ort->CreateEnv(ORT_LOGGING_LEVEL_WARNING, "wb_htp_ranker", &env), "CreateEnv");
    ocheck(ort->CreateSessionOptions(&so), "CreateSessionOptions");
    ocheck(ort->SetIntraOpNumThreads(so, threads), "SetIntraOpNumThreads");
    ocheck(ort->SetInterOpNumThreads(so, 1), "SetInterOpNumThreads");
    snprintf(path, sizeof path, "%s/heads.onnx", model);
    ocheck(ort->CreateSession(env, path, so, &heads), "CreateSession heads.onnx");
    ocheck(ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &mem), "CreateCpuMemoryInfo");
    long avail1 = proc_kb("/proc/meminfo", "MemAvailable"), rss1 = proc_kb("/proc/self/status", "VmRSS");
    printf("onnxruntime %s; QNN contexts loaded in %.0f ms; RSS %ld -> %ld kB; MemAvailable %ld -> %ld kB; "
           "perf %s; profile %s; threads %d\n", OrtGetApiBase()->GetVersionString(), qnn_ms, rss0, rss1, avail0, avail1,
           burst ? "burst" : "none", profile ? "on" : "off", threads);

    FILE *out = fopen(out_path, "wb");
    if (!out) die("%s: %s", out_path, strerror(errno));
    int maxT = 0;
    for (int k = 0; k < M.nbuckets; k++) maxT = M.buckets[k] > maxT ? M.buckets[k] : maxT;
    float *h = malloc((size_t)maxT * d * sizeof(float));
    double *scene_ms = calloc((size_t)nscenes, sizeof(double));
    double sum_total = 0, sum_exec = 0, sum_cpu = 0, sum_heads = 0, sum_embed = 0, first_total = 0;
    long lines_total = 0, first_lines = 0, calls_total = 0;
    Prof prof_all = {0};
    double prof_wall_ms = 0;
    int per_bucket_n[MAXB] = {0};
    double per_bucket_ms[MAXB] = {0};
    const char *in_names[] = {"hidden", "span_pool", "para_pool", "name_pool", "mention_pool", "facts", "has_mention"};
    const char *out_names[] = {"logits"};

    Qnn_ProfileHandle_t ph = NULL;
    if (profile) qcheck(qnn.profileCreate(backend, QNN_PROFILE_LEVEL_BASIC, &ph), "profileCreate");
    prof_debug = getenv("WB_PROF_DEBUG") ? atoi(getenv("WB_PROF_DEBUG")) : 0;
    for (int si = 0; si < nscenes; si++) {
        const char *sp = argv[first + si];
        Scene s = {0};
        load_scene(sp, &s);
        Tensor *ids = scene_tensor(&s, "input_ids");
        if (!ids || ids->type != 7 || ids->rank != 2) die("%s: no int64 input_ids [1, n]", sp);
        const int n = (int)ids->dims[1];
        int k = 0;
        while (k < M.nbuckets - 1 && n > M.buckets[k]) k++;
        if (n > M.buckets[k]) die("%s: %d tokens, more than the largest bucket", sp, n);
        if (!loaded[k]) die("%s: needs bucket %d, which was not loaded (--buckets)", sp, M.buckets[k]);
        Bucket *b = &buckets[k];
        const int T = b->T;
        double ts = now_ms(), tc = 0, te = 0, ta = 0, tm = 0, tf = 0, t1 = 0, t2 = 0;
        Prof p = {0};

        const int64_t *tok = ids->data;
        for (int t = 0; t < T; t++) {
            int64_t id = t < n ? tok[t] : M.pad_id;
            if (id < 0 || id >= M.vocab) die("%s: token id %lld out of range", sp, (long long)id);
            memcpy(h + (size_t)t * d, emb + (size_t)id * d, d * sizeof(float));
        }
        norm_inplace(h, norms, T);
        for (int j = 0; j < b->nctx; j++) b->c[j].buf[BKB].valid = b->c[j].buf[BLB].valid = 0;
        double t_embed = now_ms() - ts;

        double c0 = now_ms();  // layer 0's attention input
        cpu_step(h, T, NULL, 0, M.attn_norm[0] ? norms + d : NULL, io_named(b->attn[0], 1, "x"), b->actx[0]->buf[BX].data);
        tc += now_ms() - c0;
        for (int i = 0; i < M.layers; i++) {
            Graph *g = b->attn[i];
            IO *bias = io_named(g, 1, M.local[i] ? "local_bias" : "key_bias"), *o = io_named(g, 0, "o");
            c0 = now_ms();
            fill_bias(M.local[i] ? &b->actx[i]->buf[BLB] : &b->actx[i]->buf[BKB], bias, T, n, M.local[i]);
            Qnn_Tensor_t ins[2], outs[2];
            for (uint32_t j = 0; j < g->nin; j++) ins[j] = g->in[j].t;
            outs[0] = o->t;
            double c1 = now_ms();
            qcheck(qnn.graphExecute(g->h, ins, g->nin, outs, 1, ph, NULL), g->name);
            double c2 = now_ms();
            if (profile) prof_collect(ph, &p);

            Graph *gm = b->mlp[i];
            IO *m = io_named(gm, 1, "m"), *mo = io_named(gm, 0, "mo"), *mm = io_named(gm, 0, "mo_massive");
            double c3 = now_ms();
            Add add_o = {b->actx[i]->buf[BO].data, d, NULL, o};
            cpu_step(h, T, &add_o, 1, norms + (size_t)(2 + 2 * i) * d, m, b->mctx[i]->buf[BX].data);
            ins[0] = m->t;
            outs[0] = mo->t;
            if (mm) outs[1] = mm->t;
            double c4 = now_ms();
            qcheck(qnn.graphExecute(gm->h, ins, 1, outs, mm ? 2 : 1, ph, NULL), gm->name);
            double c5 = now_ms();
            if (profile) prof_collect(ph, &p);

            double c6 = now_ms();
            Buf *mb = b->mctx[i]->buf;
            Add adds[2] = {{mb[BO].data, d, NULL, mo}, {0}};
            if (mm) adds[0] = (Add){mb[BOMAIN].data, M.nmain, M.main_idx, mo}, adds[1] = (Add){mb[BOMASSIVE].data, M.nmassive, M.massive, mm};
            uint16_t *xnext = i + 1 < M.layers ? b->actx[i + 1]->buf[BX].data : NULL;
            const float *wn = i + 1 < M.layers && M.attn_norm[i + 1] ? norms + (size_t)(1 + 2 * (i + 1)) * d : NULL;
            IO *xn = i + 1 < M.layers ? io_named(b->attn[i + 1], 1, "x") : NULL;
            if (dump && si == 0) {  // the stream after this layer, then the next layer's input
                char name[32];
                cpu_step(h, T, adds, mm ? 2 : 1, NULL, NULL, NULL);
                snprintf(name, sizeof name, "h%02d.f32", i);
                write_f32(dump, name, h, (size_t)T * d);
                if (xn) cpu_step(h, T, NULL, 0, wn, xn, xnext);
            } else {  // one pass: add this layer's MLP output, then quantise the next layer's attention input
                cpu_step(h, T, adds, mm ? 2 : 1, wn, xn, xnext);
            }
            double c7 = now_ms();
            tc += (c1 - c0) + (c4 - c3) + (c7 - c6);
            tf += c1 - c0, t1 += c4 - c3, t2 += c7 - c6;
            ta += c2 - c1, tm += c5 - c4;
        }
        te = ta + tm;

        double th = now_ms();
        OrtValue *in[7] = {0}, *res = NULL;
        int64_t hd[2] = {n, d};
        ocheck(ort->CreateTensorWithDataAsOrtValue(mem, h, (size_t)n * d * sizeof(float), hd, 2,
                                                   ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &in[0]), "hidden");
        for (int j = 1; j < 7; j++) {
            Tensor *t = scene_tensor(&s, in_names[j]);
            if (!t || t->type != 1) die("%s: no float32 %s", sp, in_names[j]);
            ocheck(ort->CreateTensorWithDataAsOrtValue(mem, t->data, t->bytes, t->dims, t->rank,
                                                       ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &in[j]), in_names[j]);
        }
        ocheck(ort->Run(heads, NULL, in_names, (const OrtValue *const *)in, 7, out_names, 1, &res), "Run heads");
        float *logits;
        OrtTensorTypeAndShapeInfo *info;
        size_t dimc;
        int64_t ld[2];
        ocheck(ort->GetTensorMutableData(res, (void **)&logits), "GetTensorMutableData");
        ocheck(ort->GetTensorTypeAndShape(res, &info), "GetTensorTypeAndShape");
        ocheck(ort->GetDimensionsCount(info, &dimc), "GetDimensionsCount");
        if (dimc != 2) die("%s: logits of rank %zu", sp, dimc);
        ocheck(ort->GetDimensions(info, ld, 2), "GetDimensions");
        ort->ReleaseTensorTypeAndShapeInfo(info);
        double t_heads = now_ms() - th;
        double total = now_ms() - ts;

        const char *base = strrchr(sp, '/') ? strrchr(sp, '/') + 1 : sp;
        uint32_t len = (uint32_t)strlen(base), rows = (uint32_t)ld[0], cols = (uint32_t)ld[1];
        double lsum = 0;
        for (size_t j = 0; j < (size_t)rows * cols; j++) lsum += logits[j];
        fwrite(&len, 4, 1, out), fwrite(base, 1, len, out), fwrite(&rows, 4, 1, out), fwrite(&cols, 4, 1, out);
        fwrite(logits, 4, (size_t)rows * cols, out);

        if (profile) {
            prof_all.accel_us += p.accel_us, prof_all.host_rpc_us += p.host_rpc_us, prof_all.htp_rpc_us += p.htp_rpc_us;
            prof_all.execute_us += p.execute_us, prof_all.calls += p.calls;
            prof_wall_ms += te;
        }
        printf("scene %s: T %d, %d tokens, %u lines, %.1f ms (embed %.1f, HTP calls %.1f = attn %.1f + mlp %.1f, "
               "CPU norms and quantisation %.1f = bias %.1f + after attn %.1f + after mlp %.1f, heads %.1f)", base, T, n,
               s.lines, total, t_embed, te, ta, tm, tc, tf, t1, t2, t_heads);
        if (profile)
            printf(" HTP accelerator %.1f ms over %ld calls", p.accel_us / 1e3, p.calls);
        printf(", logit sum %.4f\n", lsum);
        fflush(stdout);

        ort->ReleaseValue(res);
        for (int j = 0; j < 7; j++) ort->ReleaseValue(in[j]);
        for (uint32_t j = 0; j < s.count; j++) free(s.t[j].data);
        scene_ms[si] = total;
        sum_total += total, sum_exec += te, sum_cpu += tc, sum_heads += t_heads, sum_embed += t_embed;
        lines_total += s.lines;
        calls_total += 2 * M.layers;
        per_bucket_n[k]++, per_bucket_ms[k] += total;
        if (si == 0) first_total = total, first_lines = s.lines;
    }
    fclose(out);
    double sorted_first = scene_ms[0];
    qsort(scene_ms, (size_t)nscenes, sizeof *scene_ms, cmp_double);
    printf("summary: %d scenes, %ld lines, %.1f s; %.1f ms per scene (median %.1f), %.2f ms per line; without the "
           "first (warm-up) scene %.2f ms per line\n", nscenes, lines_total, sum_total / 1e3, sum_total / nscenes,
           scene_ms[nscenes / 2], sum_total / lines_total,
           lines_total > first_lines ? (sum_total - first_total) / (lines_total - first_lines) : 0.0);
    printf("summary: per scene, embed %.1f ms, HTP calls %.1f ms (%d per scene, %.2f ms per call), CPU norms and "
           "quantisation %.1f ms, heads %.1f ms\n", sum_embed / nscenes, sum_exec / nscenes, 2 * M.layers,
           sum_exec / calls_total, sum_cpu / nscenes, sum_heads / nscenes);
    for (int k = 0; k < M.nbuckets; k++)
        if (per_bucket_n[k])
            printf("summary: T%d: %d scenes, %.1f ms per scene\n", M.buckets[k], per_bucket_n[k],
                   per_bucket_ms[k] / per_bucket_n[k]);
    if (profile && prof_all.calls)
        printf("summary: profiled %ld calls: wall %.3f ms per call, QNN execute %.3f, RPC execute %.3f, QNN accelerator %.3f, "
               "accelerator %.3f ms per call; overhead (wall - accelerator) %.3f ms per call\n", prof_all.calls,
               prof_wall_ms / prof_all.calls, prof_all.execute_us / 1e3 / prof_all.calls,
               prof_all.host_rpc_us / 1e3 / prof_all.calls, prof_all.htp_rpc_us / 1e3 / prof_all.calls,
               prof_all.accel_us / 1e3 / prof_all.calls, (prof_wall_ms - prof_all.accel_us / 1e3) / prof_all.calls);
    printf("summary: VmHWM %ld kB, VmRSS %ld kB, MemAvailable at start %ld kB, after loading %ld kB, at the end %ld kB; "
           "first scene %.1f ms\n", proc_kb("/proc/self/status", "VmHWM"), proc_kb("/proc/self/status", "VmRSS"),
           avail0, avail1, proc_kb("/proc/meminfo", "MemAvailable"), sorted_first);
    fflush(stdout);
    // Teardown: ONNX Runtime, then the contexts (the spill-fill group's first context last), the device and the
    // backend. QNN's own library teardown at exit is skipped (_exit): with grouped contexts it crashed after the
    // last scene (2026-11-19), once everything here had been released.
    ort->ReleaseSession(heads), ort->ReleaseSessionOptions(so), ort->ReleaseMemoryInfo(mem), ort->ReleaseEnv(env);
    if (ph) qnn.profileFree(ph);
    for (int k = M.nbuckets - 1; k >= 0; k--)
        for (int j = loaded[k] ? buckets[k].nctx - 1 : -1; j >= 0; j--)
            if (buckets[k].c[j].ctx != group_first) qnn.contextFree(buckets[k].c[j].ctx, NULL);
    if (group_first) qnn.contextFree(group_first, NULL);
    qnn.deviceFree(device);
    qnn.backendFree(backend);
    fflush(stdout);
    _exit(0);
}
