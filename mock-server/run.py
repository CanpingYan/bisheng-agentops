"""Start the three HTTP services used by the BISHENG retail demonstration."""

import argparse
from contextlib import ExitStack
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

import retail_source
import retail_visual
import returns_api


def origin_url(value):
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.netloc.endswith(":")
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise argparse.ArgumentTypeError(
            "填写一个 HTTP(S) 源地址，例如 http://127.0.0.1:18781"
        )
    return value.rstrip("/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="绑定地址")
    parser.add_argument("--source-port", type=int, default=retail_source.PORT)
    parser.add_argument("--visual-port", type=int, default=retail_visual.PORT)
    parser.add_argument("--returns-port", type=int, default=18781)
    parser.add_argument("--data-dir", type=Path, default=returns_api.RUNTIME)
    parser.add_argument(
        "--report-origin", type=origin_url, help="Work 下载 Word 时访问的源地址"
    )
    args = parser.parse_args()

    with ExitStack() as stack:
        source = stack.enter_context(
            retail_source.create_server(args.host, args.source_port)
        )
        # The two services run in this same process; expose only the public tool URLs to BISHENG.
        source_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
        source_origin = f"http://{source_host}:{source.server_port}"
        visual = stack.enter_context(
            retail_visual.create_server(args.host, args.visual_port, source_origin)
        )
        returns = stack.enter_context(
            returns_api.create_server(
                args.host, args.returns_port, args.data_dir, args.report_origin
            )
        )
        workers = []
        try:
            for name, service in (
                ("经营数据", source),
                ("问数图表", visual),
                ("退货调查与 OA", returns),
            ):
                worker = Thread(target=service.serve_forever, name=name, daemon=True)
                worker.start()
                workers.append((service, worker))
                print(
                    f"{name}已启动 http://{args.host}:{service.server_port}", flush=True
                )
            Event().wait()
        except KeyboardInterrupt:
            pass
        finally:
            for service, worker in workers:
                service.shutdown()
                worker.join()


if __name__ == "__main__":
    main()
