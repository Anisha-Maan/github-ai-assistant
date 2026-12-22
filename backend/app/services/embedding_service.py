"""Local embedding adapter, independent of the generation provider."""
import os
from functools import cached_property
from typing import Any

from app.core import config


def _create_low_memory_onnx_ef():
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    batch_size = max(1, config.EMBED_BATCH_SIZE)

    class LowMemoryONNXMiniLM(ONNXMiniLM_L6_V2):
        """ONNX MiniLM embedding function tuned for constrained RAM (e.g. 512 MB)."""

        @cached_property
        def model(self) -> Any:
            so = self.ort.SessionOptions()
            so.log_severity_level = 3
            so.enable_cpu_mem_arena = False
            so.enable_mem_pattern = False
            so.intra_op_num_threads = 1
            so.inter_op_num_threads = 1
            so.graph_optimization_level = self.ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            return self.ort.InferenceSession(
                os.path.join(self.DOWNLOAD_PATH, self.EXTRACTED_FOLDER_NAME, "model.onnx"),
                providers=["CPUExecutionProvider"],
                sess_options=so,
            )

        def _forward(self, documents, batch_size: int = batch_size):
            effective = max(1, min(batch_size, config.EMBED_BATCH_SIZE))
            return super()._forward(documents, batch_size=effective)

    return LowMemoryONNXMiniLM()


def create_embedding_function():
    if config.EMBEDDING_MODEL == "all-MiniLM-L6-v2":
        if config.ONNX_LOW_MEMORY:
            return _create_low_memory_onnx_ef()
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        return DefaultEmbeddingFunction()
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    return SentenceTransformerEmbeddingFunction(model_name=config.EMBEDDING_MODEL)
