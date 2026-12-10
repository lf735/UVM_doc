---
name: uvm-rag-and-examples-studio
description: >-
  Maintains client-side semantic RAG search (build_rag_embeddings.py, js/rag_engine.js),
  the 39 Interactive Example Studios (build_examples.py, uvm_sim_trace.py,
  js/example_page.js), and the 13-chapter Interactive Tutorial (build_tutorial.py,
  js/tutorial_page.js). Use when modifying RAG indexing, example simulation logs,
  visual flow steppers, or tutorial chapters.
---

# Client-Side RAG, Examples Studios & Interactive Tutorial

## 1. Client-Side Semantic RAG (`scripts/build_rag_embeddings.py`, `js/rag_engine.js`)
- Prepend contextual headers (`[UVM ... Method] [Class::method] ...`) to chunks and tag every chunk with its 10-bit `vm` version mask.
- Store embeddings as contiguous `Float32Array` binaries (`data/rag_embeddings*.bin`). Keep `rag_engine.js` fallback to `rag_embeddings.bin` without duplicating identical `.bin` files in `_site`.
- Resolve inherited OOP methods dynamically via `data/rag_graph.json` (`C.ancestors -> A::M`).
- Release ONNX/WASM memory via `session.release()` on modal close or idle timeout while retaining `Cache API` weights.

## 2. Interactive Examples (`scripts/build_examples.py`, `scripts/uvm_sim_trace.py`, `js/example_page.js`)
- Generate all 39 studios in `examples_view/` plus standalone `src_view/examples/` pages (omitting file-size/line-count badges).
- Strip Apache 2.0 license boilerplate from extracted Source Notes.
- Calibrate Visual Flow Steppers on the 5 pillar examples (`basic`, `objections`, `fifo`, `nonblocking_simple`, `primer`) against authentic simulation logs in `uvm_sim_trace.py`.

## 3. Interactive Tutorial (`tutorial_content/`, `scripts/build_tutorial.py`, `js/tutorial_page.js`)
- Data-driven from `tutorial_content/tutorial_manifest.yaml`, `chapters/*.md`, and `tutorial_capstone_graph.yaml` (no hardcoded chapter counts).
- Maintain Cytoscape inspector collapse, panel fullscreen `Esc` forwarding, and Mermaid dark/light re-rendering on theme `postMessage`.

## Validation

```bash
python scripts/verify_examples.py
python scripts/verify_example_logs.py
python scripts/verify_source_notes.py
python scripts/verify_stepper_calibration.py
python scripts/verify_tutorial.py
```

## Reference Guides
- [rag-and-examples.md](./references/rag-and-examples.md) — Client-side RAG (`TypedArrays`, `rag_graph.json`, OOP heuristics), Visual Flow Steppers, symbolic UVM simulator ([uvm_sim_trace.py](../../../scripts/uvm_sim_trace.py)), and `src_view/examples/`.
