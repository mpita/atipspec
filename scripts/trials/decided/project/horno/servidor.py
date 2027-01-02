"""La página, para quien encarga desde casa."""

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from horno import pedidos, productos


class Pagina(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory="web")

    def do_GET(self):
        if self.path == "/productos":
            return self.responde(200, productos.todos())
        return super().do_GET()

    def do_POST(self):
        if self.path != "/pedidos":
            return self.responde(404, {})
        datos = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        numero = pedidos.crear(datos["cliente"], datos["telefono"], datos["dia"], datos["lineas"], datos.get("nota", ""))
        return self.responde(201, {"numero": numero})

    def responde(self, estado, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)


def abre(puerto=8000):
    ThreadingHTTPServer(("127.0.0.1", puerto), Pagina).serve_forever()
