"""检查 ultralytics .pt 权重内嵌的类别名(names)及其索引顺序，无需安装 torch。

用法: python tools/_inspect_pt_classes.py <path/to/weights.pt> [more.pt ...]

原理: .pt 本质是 zip 容器，读取其中的 */data.pkl 并用 pickletools 反汇编
     (只解析字节码、不做反序列化，因此不需要 torch/ultralytics 依赖)，
     提取字符串与整数 token 序列，定位 names 字典特有的 (int, str) 交替结构，
     再校验 int 键是否为 0..n-1 连续递增，从而还原真实的类别索引映射。

用途: 换模型前核对新权重的类别名与顺序是否与 labels.yaml 一致，
     避免 class_id 错位导致阈值/中文名/危险类别判定全部失效。
"""
import io
import pickletools
import sys
import zipfile

STR_OPS = ("SHORT_BINUNICODE", "BINUNICODE", "UNICODE", "STRING")
INT_OPS = ("BININT", "BININT1", "BININT2", "LONG1", "INT")


def tokenize(data):
    """把 pickle 字节码拆成有序的 ('str'|'int', value) token 列表。"""
    toks = []
    for op, arg, _pos in pickletools.genops(io.BytesIO(data)):
        if op.name in STR_OPS and isinstance(arg, str):
            toks.append(("str", arg))
        elif op.name in INT_OPS and isinstance(arg, int):
            toks.append(("int", arg))
    return toks


ANCHORS = ("flame", "flipflop", "multimeter", "screwdriver", "wirestripper",
           "smoking", "smoke", "helmet", "safetyhelmet", "fall", "fallen")


def find_names_dicts(toks, min_len=2):
    """找出所有 (int,str) 交替的连续段。

    放宽为不校验键是否 0..n-1 连续：names 字典与 BatchNorm 的
    groups/padding_mode 等参数名字典都呈 (int,str) 形态，需靠内容区分。
    """
    found = []
    cur = []
    i = 0
    while i < len(toks):
        if toks[i][0] == "int" and i + 1 < len(toks) and toks[i + 1][0] == "str":
            cur.append((toks[i][1], toks[i + 1][1]))
            i += 2
            continue
        if len(cur) >= min_len:
            found.append(cur)
        cur = []
        i += 1
    if len(cur) >= min_len:
        found.append(cur)
    return found


def dump_context(toks, span=45):
    """打印首个业务类名锚点附近的 token 流，供人工辨认 names 字典结构。"""
    for i, (kind, val) in enumerate(toks):
        if kind == "str" and val in ANCHORS:
            lo, hi = max(0, i - 8), min(len(toks), i + span)
            print(f"  --- token 上下文 #{i} (锚点 {val!r}) ---")
            for j in range(lo, hi):
                k, v = toks[j]
                print(f"    [{j:5}] {k:3} {v!r}")
            return True
    print("  [WARN] token 流中未找到任何业务类名锚点")
    return False


def inspect(path):
    print("=" * 62)
    print(f"FILE: {path}")
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        print("  [SKIP] 不是 zip 容器(可能是旧版 torch.save 或已导出为其他格式)")
        return None
    pkls = [n for n in z.namelist() if n.endswith("data.pkl")]
    if not pkls:
        print("  [SKIP] 容器内未找到 data.pkl")
        return None

    results = []
    for pkl_name in pkls:
        data = z.read(pkl_name)
        toks = tokenize(data)
        dicts = find_names_dicts(toks)
        print(f"  pkl entry: {pkl_name} ({len(data)} bytes), tokens={len(toks)}")
        if not dicts:
            print("  [WARN] 未识别出 (int,str) 交替段，转用锚点上下文诊断")
            dump_context(toks)
            continue
        print(f"  候选 (int,str) 段共 {len(dicts)} 个:")
        best = None
        for d in dicts:
            vals = [v for _k, v in d]
            hit = sum(1 for v in vals if v in ANCHORS)
            tag = ""
            if hit >= 2 and (best is None or len(d) > len(best)):
                best = d
                tag = "   <== 命中业务类名"
            print(f"    len={len(d):3} hits={hit} {vals[:12]}{tag}")
        if best is None:
            print("  [WARN] 无候选段命中业务类名，转用锚点上下文诊断")
            dump_context(toks)
            continue
        print(f"  === names (nc={len(best)}) ===")
        for k, v in best:
            print(f"    {k}: {v}")
        results.append([v for _k, v in best])
    return results[0] if results else None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    outputs = {}
    for p in sys.argv[1:]:
        outputs[p] = inspect(p)

    # 多文件时做类别差异对比
    valid = [(p, n) for p, n in outputs.items() if n]
    if len(valid) >= 2:
        print("\n" + "=" * 62)
        print("=== 类别对比 ===")
        base_p, base = valid[0]
        for p, names in valid[1:]:
            same = names == base
            print(f"\n  基准 {base_p}\n  对比 {p}\n  完全一致(含顺序): {same}")
            if not same:
                print(f"    仅基准有: {sorted(set(base) - set(names))}")
                print(f"    仅对比有: {sorted(set(names) - set(base))}")
                print(f"    顺序差异: 基准={base} 对比={names}")


if __name__ == "__main__":
    main()
