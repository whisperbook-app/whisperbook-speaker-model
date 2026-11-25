package dev.chakib.wbxgpu

import android.os.Bundle
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.google.ai.edge.litert.Accelerator
import com.google.ai.edge.litert.CompiledModel
import com.google.ai.edge.litert.Environment
import org.json.JSONObject
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * v3's static encoder (.tflite, bench/xgpu/litert.py) on a list of check scenes, loaded once, with LiteRT's
 * CompiledModel API. Driven by bench/xgpu/run_phone_litert.sh.
 *
 * Instrumentation args (`am instrument -e <key> <value>`), paths relative to the app's external files dir
 * (/sdcard/Android/data/dev.chakib.wbxgpu/files, which adb can push to and pull from):
 *   model        the .tflite
 *   T            the bucket (1024, 1536 or 2048)
 *   list         a file with one scene folder per line (input_ids.raw int32 [1, T], key_bias.raw float32 [1, 1, 1, T])
 *   out          the output folder: scene k's `hidden` [1, T, 768] as float32 in <out>/Result_<k>/hidden.raw
 *   accelerator  gpu | cpu
 *   precision    fp16 | fp32 | fp16acc32 (GPU: FP16, FP32, FP16_WITH_FP32_ACCUM)
 *   backend      opencl | opengl | auto (GPU)
 *   fallback     none (default: GPU only, so CompiledModel.create fails if any op cannot run on the GPU; that is the
 *                op-coverage check) | cpu (Options(GPU, CPU): unsupported ops run on XNNPACK)
 *   cache        a folder for the GPU's compiled programs (serializeProgramCache), so a second process skips the build
 *   threads      XNNPACK threads (cpu, and the CPU fallback), default 4
 *   signature    the signature to run (the packed file, bench/xgpu/litert.py pack: T1024, T1536, T2048); default: the first
 *
 * One timed inference is `run` plus reading the output (on the GPU `run` only enqueues). The result is the
 * instrumentation status `xgpu_result` (JSON: create_ms, first_ms, median_ms, min_ms, scenes, vm_hwm_kb).
 */
@RunWith(AndroidJUnit4::class)
class XgpuBench {

    @Test
    fun bench() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val root = requireNotNull(instrumentation.targetContext.getExternalFilesDir(null))
        val model = File(root, requireNotNull(args.getString("model")) { "-e model is required" })
        val t = requireNotNull(args.getString("T")) { "-e T is required" }.toInt()
        val scenes = File(root, requireNotNull(args.getString("list"))).readLines().filter { it.isNotBlank() }
        val out = File(root, requireNotNull(args.getString("out"))).apply { mkdirs() }
        val accelerator = args.getString("accelerator", "gpu")
        val precision = args.getString("precision", "fp16")
        val backend = args.getString("backend", "opencl")
        val fallback = args.getString("fallback", "none") == "cpu"
        val cache = args.getString("cache")?.let { File(root, it).apply { mkdirs() } }
        val threads = args.getString("threads", "4").toInt()
        val signature = args.getString("signature")

        val options = when (accelerator) {
            "cpu" -> CompiledModel.Options(Accelerator.CPU).apply {
                cpuOptions = CompiledModel.CpuOptions(numThreads = threads)
            }
            "gpu" -> (if (fallback) CompiledModel.Options(Accelerator.GPU, Accelerator.CPU)
                      else CompiledModel.Options(Accelerator.GPU)).apply {
                cpuOptions = CompiledModel.CpuOptions(numThreads = threads)
                gpuOptions = CompiledModel.GpuOptions(
                    precision = when (precision) {
                        "fp16" -> CompiledModel.GpuOptions.Precision.FP16
                        "fp32" -> CompiledModel.GpuOptions.Precision.FP32
                        "fp16acc32" -> CompiledModel.GpuOptions.Precision.FP16_WITH_FP32_ACCUM
                        else -> error("precision: fp16, fp32 or fp16acc32, got $precision")
                    },
                    backend = when (backend) {
                        "opencl" -> CompiledModel.GpuOptions.Backend.OPENCL
                        "opengl" -> CompiledModel.GpuOptions.Backend.OPENGL
                        "auto" -> CompiledModel.GpuOptions.Backend.AUTOMATIC
                        else -> error("backend: opencl, opengl or auto, got $backend")
                    },
                    serializationDir = cache?.absolutePath,
                    modelCacheKey = cache?.let { model.name },
                    serializeProgramCache = cache?.let { true },
                )
            }
            else -> error("accelerator: gpu or cpu, got $accelerator")
        }

        val env = Environment.create()
        var t0 = System.nanoTime()
        val compiled = CompiledModel.create(model.absolutePath, options, env)
        val createMs = (System.nanoTime() - t0) / 1e6
        val inputs = if (signature != null) compiled.createInputBuffers(signature) else compiled.createInputBuffers()
        val outputs = if (signature != null) compiled.createOutputBuffers(signature) else compiled.createOutputBuffers()
        val ids = IntArray(t)
        val bias = FloatArray(t)
        val times = ArrayList<Double>()
        scenes.forEachIndexed { k, scene ->
            val dir = File(root, scene)
            readLe(File(dir, "input_ids.raw"), 4 * t).asIntBuffer().get(ids)
            readLe(File(dir, "key_bias.raw"), 4 * t).asFloatBuffer().get(bias)
            inputs[0].writeInt(ids)  // args_0: input_ids, args_1: key_bias (the converter's signature order)
            inputs[1].writeFloat(bias)
            t0 = System.nanoTime()
            if (signature != null) compiled.run(inputs, outputs, signature) else compiled.run(inputs, outputs)
            val h = outputs[0].readFloat()
            times += (System.nanoTime() - t0) / 1e6
            val bytes = ByteBuffer.allocate(4 * h.size).order(ByteOrder.LITTLE_ENDIAN)
            bytes.asFloatBuffer().put(h)
            File(out, "Result_$k").apply { mkdirs() }.resolve("hidden.raw").writeBytes(bytes.array())
        }
        val rest = (if (times.size > 1) times.drop(1) else times).sorted()
        val result = JSONObject()
            .put("create_ms", createMs).put("first_ms", times.first()).put("median_ms", rest[rest.size / 2])
            .put("min_ms", rest.first()).put("scenes", times.size).put("vm_hwm_kb", vmHwmKb())
            .put("accelerator", accelerator).put("precision", precision).put("backend", backend)
            .put("fallback", if (fallback) "cpu" else "none")
        instrumentation.sendStatus(0, Bundle().apply { putString("xgpu_result", "XGPU_RESULT $result") })
        compiled.close()
    }

    private fun readLe(f: File, n: Int): ByteBuffer {
        val b = f.readBytes()
        check(b.size == n) { "$f has ${b.size} bytes, expected $n" }
        return ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN)
    }

    private fun vmHwmKb(): Long =
        File("/proc/self/status").readLines().firstOrNull { it.startsWith("VmHWM:") }
            ?.removePrefix("VmHWM:")?.trim()?.removeSuffix("kB")?.trim()?.toLong() ?: -1
}
