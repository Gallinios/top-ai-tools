/* Original launch guides. Each separates documented features from hands-on tests.
   Hands-on sections stay marked "Not yet tested" until someone runs the test plan and records results. */
window.AIGuides = [
  {
    slug: "local-model-runner-laptop",
    title: "Choosing a local model runner for your laptop",
    category: "local-models",
    updated: "2026-12-21",
    intro: `<p>Running a language model on your own laptop keeps prompts private and works offline. The catch is that your laptop's memory, not the software, decides which models you can run. This guide compares three runners that take different approaches: a managed runner, a low-level engine and a single-file executable.</p>`,
    projects: [658928958, 612354784, 689773665],
    sections: [
      { h: "Start with memory, not features", html: `<p>A model has to fit in RAM, or in GPU memory if you use a GPU. Quantised models trade a little quality for a much smaller size, and all three runners below use them. As a rough rule, a model's download size is close to the memory it needs, plus headroom for the conversation. Check that size before you compare anything else.</p>` },
      { h: "Ollama: the managed option", html: `<p><strong>Documented:</strong> you install it as an application on macOS, Windows or Linux, then pull models by name from its library. It runs a background service with a local HTTP API, which many editors and chat apps can connect to. Its documentation covers the CLI, the API and how to import your own model files.</p><p><strong>Choose it if</strong> you want the shortest path from install to a working local API, and you are happy for the tool to manage model storage for you.</p><p><a href="https://github.com/ollama/ollama/tree/main/docs">Ollama documentation</a></p>` },
      { h: "llama.cpp: the engine underneath", html: `<p><strong>Documented:</strong> a C/C++ inference engine for models in the GGUF format, with CPU support and GPU back ends including Metal on Apple silicon, CUDA and Vulkan. It ships command-line tools and a server with an OpenAI-compatible endpoint, plus tools to convert and quantise models yourself.</p><p><strong>Choose it if</strong> you want control over quantisation and runtime flags, or you are embedding inference in your own software. Expect to read more documentation than with Ollama.</p><p><a href="https://github.com/ggml-org/llama.cpp/tree/master/docs">llama.cpp documentation</a></p>` },
      { h: "llamafile: one file to share", html: `<p><strong>Documented:</strong> llamafile bundles a model and its runtime into one executable that runs on several operating systems without installation, and opens a local chat page in your browser. Its README notes that Windows limits executables to 4 GB, so larger models there need the weights kept in a separate file.</p><p><strong>Choose it if</strong> you need to hand a working local model to someone who will not install developer tools.</p><p><a href="https://github.com/mozilla-ai/llamafile">llamafile README</a></p>` },
      { h: "Hands-on test", html: `<p class="untested"><strong>Not yet tested.</strong> Planned test: on one 16 GB laptop, install each runner, load the same 8-billion-parameter model at the same quantisation and record time to first answer, tokens per second and peak memory. Results will replace this paragraph, with the date and hardware stated.</p>` },
      { h: "Quick decision", html: `<ul><li>Want a local API in five minutes: <strong>Ollama</strong>.</li><li>Want maximum control or to embed inference: <strong>llama.cpp</strong>.</li><li>Want to send a colleague one file: <strong>llamafile</strong>.</li></ul>` },
    ],
  },
  {
    slug: "speech-to-text-private-recordings",
    title: "Choosing a speech-to-text tool for private recordings",
    category: "speech-audio",
    updated: "2026-12-21",
    intro: `<p>Interviews, medical dictation and legal calls often cannot be uploaded to a cloud service. All three tools here transcribe on your own machine once their models are downloaded. They differ in setup effort, speed and whether they can tell speakers apart.</p>`,
    projects: [537603333, 541269386, 576103395],
    sections: [
      { h: "Whisper: the reference", html: `<p><strong>Documented:</strong> OpenAI's Python package and command-line tool, with model sizes from tiny to large and transcription in many languages, including translation into English. It needs Python and ffmpeg. Larger models are much faster with a supported GPU.</p><p><strong>Choose it if</strong> you are comfortable with Python and want the original implementation to compare other tools against.</p><p><a href="https://github.com/openai/whisper">Whisper README</a></p>` },
      { h: "whisper.cpp: no Python, low memory", html: `<p><strong>Documented:</strong> a C/C++ port of the Whisper models that runs on CPUs, with acceleration on Apple silicon and other GPUs. It works without Python and runs on modest hardware, including phones. The example command-line tool expects 16 kHz WAV input, so you may need to convert recordings with ffmpeg first.</p><p><strong>Choose it if</strong> you need offline transcription on an ordinary laptop, or want to build transcription into a native app.</p><p><a href="https://github.com/ggml-org/whisper.cpp">whisper.cpp README</a></p>` },
      { h: "WhisperX: who said what, and when", html: `<p><strong>Documented:</strong> builds on a faster Whisper back end and adds word-level timestamps through forced alignment, plus optional speaker labels using pyannote. The speaker-labelling models require a Hugging Face access token and accepting their terms before download. Audio is still processed locally.</p><p><strong>Choose it if</strong> you need subtitles with accurate timing or meeting transcripts split by speaker.</p><p><a href="https://github.com/m-bain/whisperX">WhisperX README</a></p>` },
      { h: "Privacy checklist", html: `<ul><li>Download models in advance, then confirm the tool runs with the network disconnected.</li><li>Keep recordings and transcripts in an encrypted folder. The tools do not do this for you.</li><li>Get consent before recording anyone, and check local rules for sensitive categories such as health data.</li></ul>` },
      { h: "Hands-on test", html: `<p class="untested"><strong>Not yet tested.</strong> Planned test: transcribe the same 10-minute, two-speaker English recording on one laptop with each tool. Record wall-clock time, word error rate against a hand-checked transcript and speaker-label accuracy (WhisperX only). Results will replace this paragraph.</p>` },
    ],
  },
];
