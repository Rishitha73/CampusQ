# Assets and dependencies

Campus Mithra is an independent hackathon project. It does not claim endorsement by the university.

- [RGUKT RK Valley logo](https://www.rguktrkv.ac.in/images/Logonew.png) is included as the campus identifier. The university retains its branding rights.
- The maroon illustration was generated for this project using an [RGUKT campus gallery](https://rgukt.in/gallery/6364d3f0f495b6ab9dcf8d3b5c6e0b01/) photograph as a visual reference. The sign was changed to RGUKT for this interface.
- [Sentence Transformers all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) is distributed under Apache 2.0. The supplied quantized ONNX file and tokenizer come from the upstream repository. See `model/LICENSE.txt`. The code performs pooling and normalization locally.
- [ONNX weights](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/main/onnx/model_quint8_avx2.onnx) and [tokenizer](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/main/tokenizer.json)
- Inter, Lora and DM Sans are provided as subsets with their individual OFL notices in the frontend directory.
- Selected [Lucide](https://lucide.dev/) icons are bundled as SVG strings. See `frontend/lucide-LICENSE.txt`.
- Third-party Python libraries are installed separately using pip. Review their upstream terms, including [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html), before release or redistribution.

## Implementation references

- [Gemini text generation](https://ai.google.dev/gemini-api/docs/text-generation)
- [Gemini model catalogue](https://ai.google.dev/gemini-api/docs/models)
- [PostgreSQL and pgvector](https://github.com/pgvector/pgvector)
- [Supabase hybrid search](https://supabase.com/docs/guides/ai/hybrid-search)
- [PDF text extraction](https://pymupdf.readthedocs.io/en/latest/recipes-text.html)
