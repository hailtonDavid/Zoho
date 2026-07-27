from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
from app.collectors.website import WebsiteCrawler


def test_crawler_finds_contact_pages_and_obfuscated_emails(tmp_path):
    (tmp_path / "index.html").write_text(
        '<html><head><title>Empresa</title></head><body>'
        '<a href="/contato.html">Contato</a></body></html>',
        encoding="utf-8",
    )
    (tmp_path / "contato.html").write_text(
        '<html><head><title>Contato</title></head><body>'
        '<a href="mailto:contato@empresa.com.br">E-mail</a>'
        '<p>comercial [at] empresa [dot] com.br</p></body></html>',
        encoding="utf-8",
    )

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(tmp_path), **kwargs)

        def log_message(self, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        crawler = WebsiteCrawler("TestBot", timeout=3, delay=0, max_pages=8)
        result = crawler.crawl(
            f"http://127.0.0.1:{server.server_port}/index.html"
        )
    finally:
        server.shutdown()

    emails = {item["email"] for item in result["emails"]}
    assert "contato@empresa.com.br" in emails
    assert "comercial@empresa.com.br" in emails
    assert len(result["pages_succeeded"]) == 2
