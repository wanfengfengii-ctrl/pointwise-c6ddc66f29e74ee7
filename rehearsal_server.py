import argparse
import os

from desk.http_service import DEFAULT_SEED, create_server


def main():
    parser = argparse.ArgumentParser(description="Run the rehearsal HTTP service")
    parser.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default="rehearsal.sqlite")
    parser.add_argument("--seed", default=DEFAULT_SEED)
    args = parser.parse_args()
    role = os.environ.get("REHEARSAL_ROLE", "record")
    with create_server(args.db, args.seed, args.port, role=role) as server:
        base_handler = server.RequestHandlerClass

        class Handler(base_handler):
            def do_GET(self):
                if self.path == "/ready":
                    self._send_json(200, {"status": "ready"})
                else:
                    self._send_json(404, {"status": "not_found", "reason": "unknown_endpoint"})

        server.RequestHandlerClass = Handler
        print(server.server_port, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
