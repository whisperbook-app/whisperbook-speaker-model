"""The quick estimate's probes (compress/probe.py), against v3's static encoder.

    .venv/bin/python -m unittest tests/test_probe.py

Needs runs/v3/model.pt and models/ettin-encoder-150m (not in git). Writes into a temporary folder only.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "compress"))
import htp_encoder as he  # noqa: E402
import probe  # noqa: E402

RUN = ROOT / "runs/v3"
INT32, FLOAT = onnx.TensorProto.INT32, onnx.TensorProto.FLOAT


def shape(value):
    return [d.dim_value for d in value.type.tensor_type.shape.dim]


class Probes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        cls.model = he.load(RUN)
        cls.cpu = out / "probe-cpu.onnx"
        cls.gpu = out / "probe-gpu-T1024.onnx"
        cls.weights = probe.export_cpu_probe(cls.model, cls.cpu)
        probe.export_gpu_probe_onnx(cls.model, cls.gpu)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_cpu_probe_has_no_weights(self):
        m = onnx.load(str(self.cpu))
        inputs = {i.name for i in m.graph.input}
        for init in m.graph.initializer:
            if init.data_type == FLOAT:
                self.assertLess(int(np.prod(init.dims)), probe.SMALL, f"{init.name} is a weight left in the file")
        for name in self.weights:
            self.assertIn(name, inputs)
        self.assertLess(self.cpu.stat().st_size, 200_000)

    def test_probe_io_matches_the_bridge(self):
        for path in (self.cpu, self.gpu):
            m = onnx.load(str(path))
            ins = {i.name: i for i in m.graph.input}
            self.assertEqual(shape(ins["input_ids"]), [1, probe.BUCKET])
            self.assertEqual(ins["input_ids"].type.tensor_type.elem_type, INT32)
            self.assertEqual(shape(ins["key_bias"]), [1, 1, 1, probe.BUCKET])
            self.assertEqual(ins["key_bias"].type.tensor_type.elem_type, FLOAT)
            (out,) = m.graph.output
            self.assertEqual(out.name, "hidden")
            self.assertEqual(shape(out), [1, probe.BUCKET, probe.HIDDEN])

    @torch.no_grad()
    def test_cpu_probe_matches_the_real_layer(self):
        """With the real weights fed in, the probe is v3's static encoder stopped after layer 0, then normed."""
        g = torch.Generator().manual_seed(7)
        n = 700  # a real scene's length inside the bucket; the rest is padding
        ids = torch.randint(0, probe.VOCAB, (1, probe.BUCKET), generator=g, dtype=torch.int32)
        bias = torch.full((1, 1, 1, probe.BUCKET), he.MASK)
        bias[..., :n] = 0.0
        full = he.StaticEncoder(self.model.enc, probe.BUCKET).eval()
        full.layers, full.local = full.layers[:1], full.local[:1]  # the full embedding table, layer 0 only
        ref = full(ids, bias)[0, :n].numpy()
        session = ort.InferenceSession(str(self.cpu), providers=["CPUExecutionProvider"])
        feed = {"input_ids": ids.numpy(), "key_bias": bias.numpy(), **self.weights}
        got = session.run(["hidden"], feed)[0][0, :n]
        self.assertLess(float(np.abs(got - ref).max()), 1e-4)

    @torch.no_grad()
    def test_gpu_probe_is_the_residual_stream(self):
        """As the GPU pack (bench/gpu/gpu.py residual): no final norm, `hidden` is layer 0's residual stream."""
        m = onnx.load(str(self.gpu))
        (last,) = [n for n in m.graph.node if "hidden" in n.output]
        self.assertNotEqual(last.op_type, "LayerNormalization")
        g = torch.Generator().manual_seed(11)
        ids = torch.randint(0, probe.VOCAB, (1, probe.BUCKET), generator=g, dtype=torch.int32)
        bias = torch.zeros(1, 1, 1, probe.BUCKET)
        full = he.StaticEncoder(self.model.enc, probe.BUCKET).eval()
        full.layers, full.local = full.layers[:1], full.local[:1]
        full.final_norm = torch.nn.Identity()
        ref = full(ids, bias)[0].numpy()
        got = ort.InferenceSession(str(self.gpu), providers=["CPUExecutionProvider"]).run(
            ["hidden"], {"input_ids": ids.numpy(), "key_bias": bias.numpy()})[0][0]
        self.assertLess(float(np.abs(got - ref).max()), 1e-3)

    def test_first_layer_is_global(self):
        self.assertFalse(he.StaticEncoder(self.model.enc, probe.BUCKET).local[0])


if __name__ == "__main__":
    unittest.main()
