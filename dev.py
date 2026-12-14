"""Run locally without Vercel: python dev.py, then open http://localhost:8000"""
import importlib.util
import pathlib
from http.server import HTTPServer

here = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("chat", here / "api" / "chat.py")
chat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chat)


class Dev(chat.handler):
    def do_GET(self):
        if self.path.startswith("/api/chat"):
            return super().do_GET()
        data = (here / "index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print("http://localhost:8000")
    HTTPServer(("127.0.0.1", 8000), Dev).serve_forever()
