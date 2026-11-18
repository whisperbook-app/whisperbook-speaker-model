// Phone benchmark for the speaker ranker: seconds per line and peak memory, with the app's own
// ONNX Runtime (libonnxruntime.so 1.28.2 from whisperbook-android, copied, never modified).
//
//   ranker_bench <model.onnx> <threads> <scene.bin>...
//
// Each scene file holds the seven input tensors of compress/onnx_ranker.py's graph, written by
// bench/export_scenes.py:
//   "WBRS", u32 version (1), u32 lines, u32 tensors, then per tensor:
//   u32 name length, name, u32 ONNX element type (1 float32, 7 int64), u32 rank, i64 dims[rank], data.
// Prints one line per scene (milliseconds, lines, sum of the output logits) and a summary with
// VmHWM (peak resident memory) from /proc/self/status. The logit sums are compared with the Mac's
// (bench/export_scenes.py writes them) to check that the phone computes the same thing.
//
// Built against ONNX Runtime's C API header, asking for API version 28, the version the app ships;
// the C API only appends functions, so a newer header works.
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "onnxruntime_c_api.h"

#define API_VERSION 28
#define MAX_TENSORS 8

static const OrtApi *api;

static void check(OrtStatus *status, const char *what) {
    if (status) {
        fprintf(stderr, "error: %s: %s\n", what, api->GetErrorMessage(status));
        api->ReleaseStatus(status);
        exit(1);
    }
}

static double now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static long status_kb(const char *key) {
    FILE *f = fopen("/proc/self/status", "r");
    char line[256];
    long kb = -1;
    size_t n = strlen(key);
    if (!f) return -1;
    while (fgets(line, sizeof line, f))
        if (strncmp(line, key, n) == 0 && line[n] == ':') { kb = strtol(line + n + 1, NULL, 10); break; }
    fclose(f);
    return kb;
}

typedef struct {
    char name[64];
    uint32_t type, rank;
    int64_t dims[4];
    void *data;
    size_t bytes;
} Tensor;

typedef struct {
    uint32_t lines, count;
    Tensor t[MAX_TENSORS];
} Scene;

static void read_exact(FILE *f, void *p, size_t n, const char *path) {
    if (fread(p, 1, n, f) != n) { fprintf(stderr, "error: %s is truncated\n", path); exit(1); }
}

static void load_scene(const char *path, Scene *s) {
    FILE *f = fopen(path, "rb");
    char magic[4];
    uint32_t version;
    if (!f) { fprintf(stderr, "error: %s: %s\n", path, strerror(errno)); exit(1); }
    read_exact(f, magic, 4, path);
    read_exact(f, &version, 4, path);
    if (memcmp(magic, "WBRS", 4) || version != 1) { fprintf(stderr, "error: %s is not a scene file\n", path); exit(1); }
    read_exact(f, &s->lines, 4, path);
    read_exact(f, &s->count, 4, path);
    if (s->count > MAX_TENSORS) { fprintf(stderr, "error: %s has too many tensors\n", path); exit(1); }
    for (uint32_t i = 0; i < s->count; i++) {
        Tensor *t = &s->t[i];
        uint32_t len;
        size_t elems = 1;
        read_exact(f, &len, 4, path);
        if (len >= sizeof t->name) { fprintf(stderr, "error: %s: tensor name too long\n", path); exit(1); }
        read_exact(f, t->name, len, path);
        t->name[len] = 0;
        read_exact(f, &t->type, 4, path);
        read_exact(f, &t->rank, 4, path);
        if (t->rank > 4) { fprintf(stderr, "error: %s: rank > 4\n", path); exit(1); }
        read_exact(f, t->dims, 8 * t->rank, path);
        for (uint32_t d = 0; d < t->rank; d++) elems *= (size_t)t->dims[d];
        t->bytes = elems * (t->type == 7 ? 8 : 4);
        t->data = malloc(t->bytes ? t->bytes : 1);
        read_exact(f, t->data, t->bytes, path);
    }
    fclose(f);
}

static void free_scene(Scene *s) {
    for (uint32_t i = 0; i < s->count; i++) free(s->t[i].data);
}

static int cmp_double(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <model.onnx> <threads> <scene.bin>...\n", argv[0]);
        return 2;
    }
    api = OrtGetApiBase()->GetApi(API_VERSION);
    if (!api) { fprintf(stderr, "error: this ONNX Runtime does not offer C API version %d\n", API_VERSION); return 1; }
    printf("onnxruntime %s, C API %d\n", OrtGetApiBase()->GetVersionString(), API_VERSION);

    int threads = atoi(argv[2]);
    OrtEnv *env;
    OrtSessionOptions *opts;
    OrtSession *session;
    OrtMemoryInfo *mem;
    check(api->CreateEnv(ORT_LOGGING_LEVEL_WARNING, "ranker_bench", &env), "CreateEnv");
    check(api->CreateSessionOptions(&opts), "CreateSessionOptions");
    check(api->SetIntraOpNumThreads(opts, threads), "SetIntraOpNumThreads");
    check(api->SetInterOpNumThreads(opts, 1), "SetInterOpNumThreads");
    check(api->SetSessionGraphOptimizationLevel(opts, ORT_ENABLE_ALL), "SetSessionGraphOptimizationLevel");
    long rss_before = status_kb("VmRSS");
    double t0 = now_ms();
    check(api->CreateSession(env, argv[1], opts, &session), "CreateSession");
    double load_ms = now_ms() - t0;
    long rss_loaded = status_kb("VmRSS");
    check(api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &mem), "CreateCpuMemoryInfo");
    printf("model %s loaded in %.0f ms, threads %d, RSS %ld -> %ld kB\n", argv[1], load_ms, threads, rss_before,
           rss_loaded);

    int scenes = argc - 3;
    double *ms = calloc((size_t)scenes, sizeof *ms);
    double total_ms = 0, first_ms = 0;
    long total_lines = 0, first_lines = 0;
    const char *out_names[] = {"logits"};
    for (int k = 0; k < scenes; k++) {
        Scene s = {0};
        const char *names[MAX_TENSORS];
        OrtValue *in[MAX_TENSORS] = {0}, *out = NULL;
        load_scene(argv[3 + k], &s);
        for (uint32_t i = 0; i < s.count; i++) {
            Tensor *t = &s.t[i];
            names[i] = t->name;
            check(api->CreateTensorWithDataAsOrtValue(mem, t->data, t->bytes, t->dims, t->rank,
                                                      t->type == 7 ? ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64
                                                                   : ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,
                                                      &in[i]), "CreateTensor");
        }
        double start = now_ms();
        check(api->Run(session, NULL, names, (const OrtValue *const *)in, s.count, out_names, 1, &out), "Run");
        ms[k] = now_ms() - start;
        float *logits;
        OrtTensorTypeAndShapeInfo *info;
        size_t n;
        double sum = 0;
        check(api->GetTensorMutableData(out, (void **)&logits), "GetTensorMutableData");
        check(api->GetTensorTypeAndShape(out, &info), "GetTensorTypeAndShape");
        check(api->GetTensorShapeElementCount(info, &n), "GetTensorShapeElementCount");
        for (size_t i = 0; i < n; i++) sum += logits[i];
        api->ReleaseTensorTypeAndShapeInfo(info);
        printf("scene %s: %.1f ms, %u lines, logit sum %.4f\n", argv[3 + k], ms[k], s.lines, sum);
        total_ms += ms[k];
        total_lines += s.lines;
        if (k == 0) { first_ms = ms[k]; first_lines = s.lines; }
        api->ReleaseValue(out);
        for (uint32_t i = 0; i < s.count; i++) api->ReleaseValue(in[i]);
        free_scene(&s);
    }
    qsort(ms, (size_t)scenes, sizeof *ms, cmp_double);
    long warm_lines = total_lines - first_lines;
    printf("summary: %d scenes, %ld lines, %.1f ms total, %.2f ms per line, median %.1f ms per scene, "
           "%.2f ms per line without the first (warm-up) scene, VmHWM %ld kB\n",
           scenes, total_lines, total_ms, total_ms / (total_lines ? total_lines : 1), ms[scenes / 2],
           warm_lines ? (total_ms - first_ms) / warm_lines : 0.0, status_kb("VmHWM"));
    free(ms);
    api->ReleaseMemoryInfo(mem);
    api->ReleaseSession(session);
    api->ReleaseSessionOptions(opts);
    api->ReleaseEnv(env);
    return 0;
}
