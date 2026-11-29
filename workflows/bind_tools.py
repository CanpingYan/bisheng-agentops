"""从一份本机画布导出获取 API 工具组 ID，并生成两个可导入的演示画布。"""

import argparse
import hashlib
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
KEY_PATTERN = re.compile(r"tool_type_([1-9]\d*)_([0-9a-f]{32})")
TEMPLATE_PREFIX = "__TOOL__:"


def operation_digest(operation_id):
    return hashlib.md5(operation_id.encode("utf-8"), usedforsecurity=False).hexdigest()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_probe_keys(path):
    graph = load_json(path)
    for node in graph.get("nodes", []):
        data = node.get("data", {})
        if data.get("type") == "tool":
            match = KEY_PATTERN.fullmatch(data.get("tool_key") or "")
            if match:
                yield match.groups()


def read_operations(schema_path):
    schema = load_json(schema_path)
    return {
        operation["operationId"]
        for path in schema["paths"].values()
        for operation in path.values()
        if isinstance(operation, dict) and "operationId" in operation
    }


def bind_graph(name, schema_path, probe_keys):
    operations = read_operations(schema_path)
    supported_digests = {operation_digest(name) for name in operations}
    group_ids = {group_id for group_id, digest in probe_keys if digest in supported_digests}
    if len(group_ids) != 1:
        raise ValueError(f"{name} 需要恰好一个匹配的工具组，请检查本机探针画布")
    group_id = next(iter(group_ids))
    graph = load_json(HERE / f"{name}.json")
    for node in graph["nodes"]:
        data = node["data"]
        if data["type"] == "tool":
            binding = data["tool_key"]
            operation_id = binding.removeprefix(TEMPLATE_PREFIX)
            if not binding.startswith(TEMPLATE_PREFIX) or operation_id not in operations:
                raise ValueError(f"{name} 存在无法识别的工具绑定")
            data["tool_key"] = f"tool_type_{group_id}_{operation_digest(operation_id)}"
    return graph


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path, help="每个模拟工具组选一个工具加入画布后导出的 JSON")
    parser.add_argument("--output-dir", type=Path, required=True, help="生成的可导入 JSON 的目录")
    args = parser.parse_args()
    tools_dir = HERE.parent / "tools"
    schemas = {
        "retail-visual": tools_dir / "retail-visual.openapi.json",
        "returns-analysis": tools_dir / "returns-business.openapi.json",
    }
    if args.output_dir.resolve() == HERE:
        parser.error("请选择独立的输出目录，保留仓库内的工作流模板")
    try:
        probe_keys = tuple(read_probe_keys(args.probe))
        graphs = {name: bind_graph(name, schema, probe_keys) for name, schema in schemas.items()}
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, graph in graphs.items():
            output = args.output_dir / f"{name}.json"
            output.write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(output)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
