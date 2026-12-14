"""Run locally without Vercel: python dev.py, then open http://localhost:8000"""
import importlib.util
import pathlib
from http.server import HTTPServer

spec = importlib.util.spec_from_file_location("chat", pathlib.Path(__file__).parent / "api" / "chat.py")
chat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chat)

if __name__ == "__main__":
    print("http://localhost:8000")
    HTTPServer(("127.0.0.1", 8000), chat.handler).serve_forever()
