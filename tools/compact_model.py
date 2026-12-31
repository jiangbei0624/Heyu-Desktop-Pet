"""Build-time only. Repack the small Mandarin Zipformer CTC graph for the trial.

The runtime still uses ordinary ONNX tensors and stock CPU operators. Coarse
quantisation is restricted to large dense layers, preserving normalisation,
convolutions, attention biases, embeddings and projection of the output tokens.
"""

import argparse
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto as T
from onnx import helper
from onnx import numpy_helper as nh


def stable_order(graph):
    # This export contains If bodies that capture a parent tensor before its
    # producer. Preserve independent order while satisfying those dependencies.
    import graphlib

    nodes = list(graph.node)
    by_output = {o: i for i, node in enumerate(nodes) for o in node.output if o}
    captured = set()
    dependencies = {}
    internal = set(by_output) | {t.name for t in graph.input} | {v.name for v in graph.initializer}
    for i, node in enumerate(nodes):
        required = {s for s in node.input if s}
        for a in node.attribute:
            if a.type == onnx.AttributeProto.GRAPH:
                required.update(stable_order(a.g))
            if a.type == onnx.AttributeProto.GRAPHS:
                for sub in a.graphs:
                    required.update(stable_order(sub))
        captured.update(required - internal)
        dependencies[i] = sorted({by_output[r] for r in required if r in by_output})
    result = [nodes[i] for i in graphlib.TopologicalSorter(dependencies).static_order()]
    del graph.node[:]
    graph.node.extend(result)
    return captured


def quant(src, dest, step):
    net = onnx.load(str(src))
    assert next(v.value for v in net.metadata_props if v.key == "model_type") == "zipformer2_ctc"
    g = net.graph
    matrices = {n.input[1] for n in g.node if n.op_type == "MatMulInteger"}
    keep = []
    init = []
    nodes = []
    amount = 0
    for w in g.initializer:
        if w.data_type == T.FLOAT and len(w.raw_data) >= 131072 and len(w.dims) == 2:
            # Constant matrices shared via Identity with multiple subgraphs.
            # Restore the equivalent FP32 type with a standard constant op.
            v = nh.to_array(w)
            scale = np.array(np.max(np.abs(v)) / 127.0, dtype=np.float32)
            if scale > 0:
                name = "trial." + w.name
                quant = np.rint(v / scale).clip(-127, 127).astype("int8")
                init += [
                    nh.from_array(quant, name + ".q"),
                    nh.from_array(scale, name + ".scale"),
                    nh.from_array(np.array(0, dtype=np.int8), name + ".zero"),
                ]
                nodes.append(
                    helper.make_node(
                        "DequantizeLinear",
                        [name + ".q", name + ".scale", name + ".zero"],
                        [w.name],
                        name=name + ".restore",
                    )
                )
                continue
        if (
            w.data_type == T.INT8
            and w.name in matrices
            and len(w.raw_data) >= 8192
            and len(w.dims) == 2
            and min(w.dims) >= 48
            and 1000 not in w.dims
            and step > 1
        ):
            a = nh.to_array(w).astype("float32")
            q = step
            if np.std(a) < 11:
                q = max(1, step - 1)
            a = (np.rint(a / q) * q).clip(-127, 127).astype("int8")
            w.CopyFrom(nh.from_array(a, w.name))
            amount += a.size
        keep.append(w)
    del g.initializer[:]
    g.initializer.extend(keep + init)
    old = list(g.node)
    del g.node[:]
    g.node.extend(nodes + old)
    del g.value_info[:]
    assert not stable_order(g)
    onnx.checker.check_model(net)
    dest.parent.mkdir(exist_ok=True, parents=True)
    onnx.save(net, str(dest))
    print(
        "Quantised",
        amount,
        "INT8 weights,",
        len(nodes),
        "float matrices.",
        dest,
        dest.stat().st_size,
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("src", type=Path)
    p.add_argument("dst", type=Path)
    p.add_argument("--step", default=3, type=int, choices=range(1, 7))
    p = p.parse_args()
    assert p.src.resolve() != p.dst.resolve()
    quant(p.src, p.dst, p.step)
