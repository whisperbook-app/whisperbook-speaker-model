# Qualcomm QAIRT/QNN licence precedents: runtime libraries and context binaries

Research date: 2026-11-20. Read-only web research. **Not legal advice.**

## Summary

1. Qualcomm publishes the QAIRT runtime itself on Maven Central (`com.qualcomm.qti:qnn-runtime`, every version from 2.26.0 to 2.52.0, **2.44.0 included**). The licence it names is the "Qualcomm AI Hub Model License", whose grant matches our AI Stack grant word for word, including "as incorporated in Your software application" and no standalone redistribution.
2. Microsoft (ONNX Runtime) and PyTorch (ExecuTorch) do not repackage the Qualcomm `.so` files in their Android AARs. They declare a dependency on Qualcomm's `qnn-runtime`, so the libraries reach the APK from Qualcomm's own artifact. None of them cites a special agreement.
3. Qualcomm publishes chipset-specific compiled assets (QNN context binaries, Genie bundles) for anyone to download. Since January 2026 its Hugging Face repos list only the upstream model's licence. Until then they linked a separate proprietary licence "for the compiled assets".
4. Qualcomm's AI Hub FAQ says compiled outputs of a model you bring usually carry that model's licence. Many third parties publish QNN context binaries under the upstream model's licence (MIT, Apache-2.0, Llama, OpenRAIL). The ones I checked leave out `libQnn*.so`. I found no takedown.
5. Unknown: the AI Hub Terms of Service text, the 2.44 SDK `LICENSE.pdf`, and whether a context binary contains Qualcomm-copyrighted code. Whether a context binary is "Software" or a "derivative of the Software" under the licence is a question for a lawyer.

## Q1. Qualcomm's own practice with compiled assets

- **Context binaries and Genie bundles are published openly.** The `qualcomm/Qwen3-8B` card links per-chipset GENIE zips built with QAIRT 2.51 on `qaihub-public-assets.s3…` [S1]. Smaller models ship ONNX, `qnn_dlc` and TFLite zips [S2]. `qualcomm/context-binaries` hosts SAM and SD1.5 zips, used "as part of the Qualcomm® driver installation" [S3].
- **Licence labels.** HF metadata and the repo `LICENSE` now point only to the original model's licence, for example Apache-2.0 for Qwen3-8B [S1]. On 2026-01-13 Qualcomm's bot removed the README line "The license for the compiled assets for on-device deployment can be found" [S4]. That line linked `Qualcomm AI Hub Proprietary License.pdf`. The same commit removed a `LICENSE` sentence that sent the deployable `.bin` files to `DEPLOYMENT_MODEL_LICENSE.pdf` [S4]. The PDF is still online (created 2024-08-19). Its title is "AI Model & Software License", and its section 1 grant matches our AI Stack grant, including the no-standalone sentence [S5].
- **Upstream licence decides publication.** The Llama-3.2-3B-SSD card states: "Due to licensing restrictions, we cannot distribute pre-exported model assets for this model." [S6]
- **AI Hub FAQ on your own model's outputs:** "deployed assets you get out of AI Hub typically have the same distribution license" as your model. The FAQ also says that a model which is your own IP is yours to distribute, and points to a Terms of Service for details [S7].
- **AI Hub Terms of Service: not found.** The FAQ footer links only to Qualcomm's general website Terms of Use [S8], and `/terms` URLs return 404. I did not log in.

## Q2. Third parties shipping QAIRT/QNN runtime libraries

| Project | What ships the Qualcomm `.so` files | Licence notice for them |
|---|---|---|
| **Qualcomm, Maven Central** `com.qualcomm.qti:qnn-runtime` 2.26.0–2.52.0 [S9] | Qualcomm itself. ExecuTorch docs say `libQnnHtp.so` in the APK is "bundled from the com.qualcomm.qti:qnn-runtime artifact" [S12] | POM: "Qualcomm AI Hub Model License", linking `softwarecenter…/ai_model_hub/v1/LICENSE.pdf`. Grant: "distribute and sublicense the Software solely in object code format", as incorporated in your app, not standalone [S10] |
| **Microsoft** `com.microsoft.onnxruntime:onnxruntime-android-qnn` (1.29.0) [S11] | Not repackaged. The POM depends on `com.qualcomm.qti:qnn-runtime` (2.42.0; 2.27.0 for 1.20.0) | AAR declared MIT. No Qualcomm agreement cited |
| **PyTorch** `org.pytorch:executorch-android-qnn` 1.5.1 [S12] | Same pattern: depends on `qnn-runtime` 2.37.0 | BSD-3 for ExecuTorch |
| **ONNX Runtime QNN EP**, Windows NuGet and PyPI `onnxruntime-qnn` [S13][S14] | Docs: "The required QNN dependency libraries are included in the OnnxRuntime packages." Since 2.x the PyPI package is "maintained by Qualcomm" | Declared MIT. NuGet licence text names only Microsoft. I could not list the wheel contents (the PyPI inspector shows a bot check, which I did not bypass) |
| **Local Dream** (Android SD app, about 4k stars) [S15] | CMake copies `libQnnHtp*.so`, stub and skel from QAIRT 2.51 into the APK | Copies the SDK's `LICENSE.pdf`, `NOTICE.txt` and `QNN_NOTICE.txt` into the app's `assets/licenses/` |
| **sherpa-onnx** [S16] | No runtime libraries. Users fetch the SDK and copy the `.so` files themselves | none |
| **llama.cpp Hexagon** route, used by h2loop [S17] | Its own DSP kernels. Card: "no Qualcomm libraries at runtime" | n/a |

Qualcomm's own QNN tutorial tells developers to copy `libQnnHtp.so`, `libQnnHtpV*Stub.so`, `libQnnHtpV*Skel.so` and `libQnnSystem.so` into `app/src/main/jniLibs/arm64-v8a`. It adds: "Users can also obtain packages via Maven Central" [S18].

## Q3. Third parties publishing QNN context binaries

| Repo | Contents | Declared licence | QAIRT libs included? |
|---|---|---|---|
| `runanywhere/moonshine_tiny_HNPU` [S19] | v75/v79/v81 `.bin` | **MIT** (upstream) | no |
| `runanywhere/llama3_2_1b_HNPU` [S19] | v79/v81 `.bin` | llama3.2 | no |
| `h2loop-ai/gemma-4-e2b-hexagon` [S17] | v79/v81 `.bin` | gemma | no. The SDK is "Qualcomm-licensed and not redistributable here" |
| `pisces312-hf/Qwen3-4B-Instruct-2507-QNN-Genie` [S20] | Genie `.bin` (QAIRT 2.45) | Apache-2.0 | no. NOTICE: "Only the compiled model artifact produced BY the toolchain is redistributed." |
| `latentdivergence/sd15-npu-8elite` [S21] | `*_qairt_context.bin` built on AI Hub | creativeml-openrail-m | no |
| `PowerServe/Llama-3.1-8B-…-QNN29-8G3` [S22] | `qnn/*.bin` | Apache-2.0 | no |
| `xororz/AnythingV5`, `xororz/sd-qnn` [S23] | `clip_8gen*.bin`, QNN zips | none declared | no top-level `.so` (zip contents unchecked) |
| k2-fsa sherpa-onnx GitHub release `asr-models-qnn-binary` [S16] | at least 1,000 per-SoC archives (the API listing stops at 1,000). "Context binary files in this page are generated using qnn sdk 2.40.0.251030" | repo Apache-2.0 | no |

Some of these repos date back to January 2025. Searches for takedowns, DMCA notices or Qualcomm objections found nothing [S24]. That shows only that nothing has been reported, not that Qualcomm consents.

## Q4. Qualcomm's own statements

- **Licence text published online:** the AI Model Hub License v1 PDF (Last-Modified 2024-06-13) [S10] and the AI Hub Proprietary License PDF (2024-08-19) [S5]. Both use the same QuIC template as our 2.52 AI Stack licence: "Software" is defined as software, tool and documentation, grant (iv) covers distribution in object code inside your app, and standalone distribution is excluded. Both also make the licensee solely responsible for "outputs … created by or used with such Software". They forbid using "the Software or derivatives of the Software" for listed use cases. The list differs between the two documents. The AI Model Hub list includes, among others, education and law enforcement.
- **2.44 coverage.** `qnn-runtime:2.44.0` was published on Maven around 2026-03-02 under the AI Model Hub License [S9]. That is a public Qualcomm licence for the 2.44.0 runtime as Qualcomm distributes it. It is not necessarily the `LICENSE.pdf` inside the 2.44.0.260225 SDK zip.
- **Forums and issues.** Old QDN forum links now redirect to Qualcomm's support forum (mysupport.qualcomm.com), which I could not read without a login [S25]. I found no forum answer or `quic/*` / `qualcomm/*` GitHub issue about redistributing the libraries or context binaries.
- **Pages I could not read:** Dragonwing's context-binaries page (login wall) [S26]; the AI Hub ToS.

## Q5. Bottom line

### Proof (primary source quoted or read)
- Qualcomm redistributes QAIRT runtime libraries publicly, including 2.44.0, under a licence whose grant matches ours: object code, inside your app, not standalone [S9][S10].
- Microsoft's and PyTorch's Android AARs take the libraries from Qualcomm's Maven artifact. Qualcomm's tutorial tells developers to put the libraries in `jniLibs` [S11][S12][S18].
- Local Dream ships the SDK's `.so` files inside its APK together with the SDK's `LICENSE.pdf` and NOTICE files [S15].
- Qualcomm publishes per-chipset context binaries and Genie bundles. Since 2026-01-13 it labels them only with the upstream model licence. Before that it applied a proprietary licence built on the same template [S1][S4][S5].
- The AI Hub FAQ says your model's compiled outputs usually carry your model's licence [S7].
- At least eight third-party repos publish QNN context binaries under the upstream model's licence, one of them MIT. The ones I checked leave out QAIRT libraries [S16]–[S23].

### Inference
- (a) Shipping `libQnnHtp.so`, `libQnnSystem.so` and the V73 stub and skel inside the APK is how everyone does it, and the grant permits it. Projects commonly either take the libraries from `com.qualcomm.qti:qnn-runtime` or copy the SDK's `LICENSE.pdf` and NOTICE files into the app.
- (b) Publishing MIT context binaries without the runtime libraries matches both Qualcomm's current labelling and community practice. The FAQ statement covers AI Hub outputs, not local `qnn-context-binary-generator` outputs. The toolchain is the same, so the reasoning likely carries over, but Qualcomm has not said so.
- Qualcomm's compiled assets carried a proprietary licence in 2024, so Qualcomm once treated them as its own licensed "Software". The January 2026 change fits with Qualcomm no longer claiming that, but it has not said so.

### Unknown (a lawyer should look at the first two)
- Whether a context binary is "Software" or a "derivative of the Software" under the AI Stack licence. This decides whether the use restrictions and the no-standalone rule reach published `.bin` files.
- Whether context binaries embed Qualcomm-copyrighted code, such as compiled kernels. No public source documents this.
- The text of the 2.44.0.260225 SDK `LICENSE.pdf`, and the AI Hub Terms of Service.
- Which files the `qnn-runtime:2.44.0` AAR contains, for example the V73 skel. I did not download it.
- Whether Microsoft, Meta or Qualcomm have private agreements. None is cited publicly.

## Sources

- [S1] https://huggingface.co/qualcomm/Qwen3-8B/raw/main/README.md · /raw/main/release_assets.json
- [S2] https://huggingface.co/qualcomm/CVT/raw/main/release_assets.json
- [S3] https://huggingface.co/qualcomm/context-binaries · https://huggingface.co/api/models/qualcomm/context-binaries
- [S4] https://huggingface.co/qualcomm/MNASNet05/commit/b77e6b4e98db367667dba8ff49852ee9a6df7054 (date via `/api/models/qualcomm/MNASNet05/revision/b77e6b4…`)
- [S5] https://qaihub-public-assets.s3.us-west-2.amazonaws.com/qai-hub-models/Qualcomm+AI+Hub+Proprietary+License.pdf
- [S6] https://huggingface.co/qualcomm/Llama-v3.2-3B-Instruct-SSD/raw/main/README.md
- [S7] https://workbench.aihub.qualcomm.com/docs/hub/faq.html
- [S8] https://www.qualcomm.com/site/terms-of-use
- [S9] https://repo1.maven.org/maven2/com/qualcomm/qti/qnn-runtime/maven-metadata.xml · …/2.44.0/qnn-runtime-2.44.0.pom
- [S10] https://softwarecenter.qualcomm.com/api/download/software/licenses/ai_model_hub/v1/LICENSE.pdf
- [S11] https://repo1.maven.org/maven2/com/microsoft/onnxruntime/onnxruntime-android-qnn/1.29.0/onnxruntime-android-qnn-1.29.0.pom
- [S12] https://repo1.maven.org/maven2/org/pytorch/executorch-android-qnn/1.5.1/executorch-android-qnn-1.5.1.pom · https://docs.pytorch.org/executorch/main/android-qualcomm.html
- [S13] https://onnxruntime.ai/docs/execution-providers/QNN-ExecutionProvider.html · https://www.nuget.org/packages/Microsoft.ML.OnnxRuntime.QNN/1.24.4/License
- [S14] https://pypi.org/pypi/onnxruntime-qnn/json · https://github.com/onnxruntime/onnxruntime-qnn
- [S15] https://github.com/xororz/local-dream (`app/src/main/cpp/CMakeLists.txt`, `build.sh`, `LICENSE`)
- [S16] https://k2-fsa.github.io/sherpa/onnx/qnn/models.html · https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models-qnn-binary
- [S17] https://huggingface.co/h2loop-ai/gemma-4-e2b-hexagon
- [S18] https://docs.qualcomm.com/bundle/publicresource/80-63442-10/topics/tutorial_java_application.md
- [S19] https://huggingface.co/runanywhere/moonshine_tiny_HNPU · https://huggingface.co/runanywhere/llama3_2_1b_HNPU
- [S20] https://huggingface.co/pisces312-hf/Qwen3-4B-Instruct-2507-QNN-Genie/raw/main/NOTICE
- [S21] https://huggingface.co/latentdivergence/sd15-npu-8elite
- [S22] https://huggingface.co/PowerServe/Llama-3.1-8B-PowerServe-QNN29-8G3
- [S23] https://huggingface.co/xororz/AnythingV5 · https://huggingface.co/xororz/sd-qnn
- [S24] Web searches for takedowns, DMCA notices and Qualcomm objections concerning QNN context binaries on Hugging Face, 2026-11-20: none found.
- [S25] https://developer.qualcomm.com/forum/qdn-forums/software/qualcomm-neural-processing-sdk/56957 (redirects to mysupport.qualcomm.com; not readable)
- [S26] https://dragonwingdocs.qualcomm.com/Ubuntu/ai-workflows/context-binaries.md (login required)
