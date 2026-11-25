// mnn_runner: v3's static encoder (.mnn, bench/xgpu/mnn.py) on a list of check scenes, with MNN's Module API on one
// backend, loaded once. The cross-vendor GPU spike's phone runner (bench/xgpu/run_phone_mnn.sh).
//
//   mnn_runner --model M --T 1024 --list L --out DIR [--backend opencl|vulkan|cpu] [--precision high|normal|low]
//              [--gpu-mode N] [--threads 4] [--cache FILE]
//
// L holds one scene folder per line (as bench/gpu/gpu.py inputs writes them: input_ids.raw int32 [1, T],
// key_bias.raw float32 [1, 1, 1, T]). Scene k's output `hidden` [1, T, 768] is written as float32 to
// DIR/Result_<k>/hidden.raw, the layout bench/gpu/gpu.py collect reads. Timing per scene covers onForward, compute
// and the wait until the output is readable on the host (MNN's ModuleBasic convention); the copy back is not timed.
// The last stdout line is one JSON object: load_ms, first_ms, median_ms, min_ms, scenes, vm_hwm_kb, backend_reported.
//
// --gpu-mode is MNN's MNNGpuMode bitmask, passed as ScheduleConfig::numThread for OpenCL and Vulkan (zimage-phone's
// mnn_bench defaults: OpenCL 80 = TUNING_FAST | MEMORY_BUFFER, Vulkan 4 = TUNING_WIDE). --cache keeps OpenCL's
// tuned and built kernels in FILE (RuntimeManager::setCache) so a second process can skip the build; the cache is
// written back after the first scene. The backup backend is the CPU: with a libMNN built with OPENCL_FALLBACK_LOG
// and MNN_OP_SUPPORT_LOG (zimage-phone's build), every op the GPU backend hands to the CPU is logged.

#include <MNN/Interpreter.hpp>
#include <MNN/MNNForwardType.h>
#include <MNN/Tensor.hpp>
#include <MNN/expr/Executor.hpp>
#include <MNN/expr/ExprCreator.hpp>
#include <MNN/expr/Module.hpp>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <string>
#include <sys/stat.h>
#include <vector>

using namespace MNN;
using namespace MNN::Express;

namespace {

double ms(std::chrono::steady_clock::time_point a, std::chrono::steady_clock::time_point b) {
    return std::chrono::duration<double, std::milli>(b - a).count();
}

long vmHwmKb() {
    std::ifstream f("/proc/self/status");
    std::string line;
    while (std::getline(f, line))
        if (line.rfind("VmHWM:", 0) == 0) return std::atol(line.c_str() + 6);
    return -1;
}

template <typename T> bool readRaw(const std::string& path, T* dst, size_t n) {
    std::ifstream f(path, std::ios::binary);
    f.read(reinterpret_cast<char*>(dst), (std::streamsize)(n * sizeof(T)));
    return (size_t)f.gcount() == n * sizeof(T);
}

const char* forwardName(int t) {
    switch (t) {
        case MNN_FORWARD_CPU: return "CPU";
        case MNN_FORWARD_OPENCL: return "OPENCL";
        case MNN_FORWARD_VULKAN: return "VULKAN";
        default: return "OTHER";
    }
}

}  // namespace

int main(int argc, char** argv) {
    std::string model, list, outDir, backend = "opencl", precision = "normal", cache;
    int T = 0, gpuMode = -1, threads = 4;
    for (int i = 1; i + 1 < argc; i += 2) {
        std::string k = argv[i], v = argv[i + 1];
        if (k == "--model") model = v;
        else if (k == "--T") T = std::atoi(v.c_str());
        else if (k == "--list") list = v;
        else if (k == "--out") outDir = v;
        else if (k == "--backend") backend = v;
        else if (k == "--precision") precision = v;
        else if (k == "--gpu-mode") gpuMode = std::atoi(v.c_str());
        else if (k == "--threads") threads = std::atoi(v.c_str());
        else if (k == "--cache") cache = v;
        else { std::fprintf(stderr, "mnn_runner: unknown option %s\n", k.c_str()); return 2; }
    }
    if (model.empty() || list.empty() || outDir.empty() || T <= 0) {
        std::fprintf(stderr, "usage: mnn_runner --model M --T 1024 --list L --out DIR [--backend opencl|vulkan|cpu] "
                             "[--precision high|normal|low] [--gpu-mode N] [--threads 4] [--cache FILE]\n");
        return 2;
    }
    std::vector<std::string> scenes;
    {
        std::ifstream f(list);
        std::string line;
        while (std::getline(f, line))
            if (!line.empty()) scenes.push_back(line);
    }

    auto t0 = std::chrono::steady_clock::now();
    ScheduleConfig config;
    config.type = backend == "vulkan" ? MNN_FORWARD_VULKAN : backend == "cpu" ? MNN_FORWARD_CPU : MNN_FORWARD_OPENCL;
    config.backupType = MNN_FORWARD_CPU;
    config.numThread = threads;
    if (config.type == MNN_FORWARD_OPENCL) config.numThread = gpuMode >= 0 ? gpuMode : (MNN_GPU_TUNING_FAST | MNN_GPU_MEMORY_BUFFER);
    if (config.type == MNN_FORWARD_VULKAN) config.numThread = gpuMode >= 0 ? gpuMode : MNN_GPU_TUNING_WIDE;
    BackendConfig bc;
    bc.precision = precision == "high" ? BackendConfig::Precision_High
                 : precision == "low" ? BackendConfig::Precision_Low : BackendConfig::Precision_Normal;
    config.backendConfig = &bc;
    std::shared_ptr<Executor::RuntimeManager> rt(Executor::RuntimeManager::createRuntimeManager(config),
                                                 Executor::RuntimeManager::destroy);
    if (!rt) { std::fprintf(stderr, "mnn_runner: cannot create a %s runtime\n", backend.c_str()); return 1; }
    if (!cache.empty()) rt->setCache(cache);
    Module::Config mc;
    mc.shapeMutable = false;
    std::shared_ptr<Module> net(Module::load({"input_ids", "key_bias"}, {"hidden"}, model.c_str(), rt, &mc), Module::destroy);
    if (!net) { std::fprintf(stderr, "mnn_runner: cannot load %s\n", model.c_str()); return 1; }
    const double loadMs = ms(t0, std::chrono::steady_clock::now());

    VARP ids = _Input({1, T}, NCHW, halide_type_of<int32_t>());
    VARP bias = _Input({1, 1, 1, T}, NCHW, halide_type_of<float>());
    std::vector<double> times;
    mkdir(outDir.c_str(), 0755);
    for (size_t k = 0; k < scenes.size(); ++k) {
        if (!readRaw(scenes[k] + "/input_ids.raw", ids->writeMap<int32_t>(), (size_t)T) ||
            !readRaw(scenes[k] + "/key_bias.raw", bias->writeMap<float>(), (size_t)T)) {
            std::fprintf(stderr, "mnn_runner: cannot read scene %s\n", scenes[k].c_str());
            return 1;
        }
        auto a = std::chrono::steady_clock::now();
        std::vector<VARP> outs = net->onForward({ids, bias});
        if (outs.size() != 1 || outs[0] == nullptr) { std::fprintf(stderr, "mnn_runner: no output\n"); return 1; }
        Variable::compute(outs);
        auto tensor = (Tensor*)outs[0]->getTensor();
        if (tensor == nullptr) { std::fprintf(stderr, "mnn_runner: forward failed\n"); return 1; }
        tensor->wait(Tensor::MAP_TENSOR_READ, true);
        times.push_back(ms(a, std::chrono::steady_clock::now()));
        VARP out = outs[0];
        if (out->getInfo()->order == NC4HW4) out = _Convert(out, NCHW);
        const float* p = out->readMap<float>();
        const size_t n = (size_t)out->getInfo()->size;
        std::string dir = outDir + "/Result_" + std::to_string(k);
        mkdir(dir.c_str(), 0755);
        std::ofstream f(dir + "/hidden.raw", std::ios::binary | std::ios::trunc);
        f.write(reinterpret_cast<const char*>(p), (std::streamsize)(n * sizeof(float)));
        if (k == 0 && !cache.empty()) rt->updateCache();
    }
    int reported = -1;
    rt->getInfo(Interpreter::BACKENDS, &reported);
    std::vector<double> rest(times.begin() + (times.size() > 1 ? 1 : 0), times.end());
    std::sort(rest.begin(), rest.end());
    const double median = rest[rest.size() / 2];
    std::printf("{\"load_ms\": %.1f, \"first_ms\": %.1f, \"median_ms\": %.1f, \"min_ms\": %.1f, \"scenes\": %zu, "
                "\"vm_hwm_kb\": %ld, \"backend_reported\": \"%s\"}\n",
                loadMs, times[0], median, rest[0], times.size(), vmHwmKb(), reported < 0 ? "unknown" : forwardName(reported));
    return 0;
}
