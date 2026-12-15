import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import buscar

CFG = json.loads((buscar.RAIZ / "config.json").read_text(encoding="utf-8"))


def job(titulo, texto="", url="https://x.test/1", empresa="ACME"):
    return {"titulo": titulo, "texto": texto, "url": url, "empresa": empresa, "lugar": "Remoto",
            "publicado": buscar.iso(buscar.AHORA), "fuente": "prueba", "nivel_alto": False}


class Pruebas(unittest.TestCase):
    def test_puntaje(self):
        self.assertIsNone(buscar.puntuar(job("Senior Python Developer"), CFG))
        self.assertIsNone(buscar.puntuar(job("Sr. Backend Developer"), CFG))
        self.assertIsNone(buscar.puntuar(job("Contador junior", "excel sql"), CFG))
        pts, hab = buscar.puntuar(job("Junior .NET Developer", "C#, SQL Server y React"), CFG)
        self.assertIn(".net", hab)
        self.assertIn("c#", hab)
        self.assertGreater(pts, 20)

    def test_java_no_es_javascript(self):
        self.assertNotIn("java", buscar.puntuar(job("Developer", "JavaScript"), CFG)[1])

    def test_sin_duplicados(self):
        a = job("Junior React Developer")
        b = job("Junior React Developer", url="https://x.test/2")
        primero = buscar.procesar([a, b], [], CFG)
        self.assertEqual(len(primero), 1)
        self.assertEqual(len(buscar.procesar([a], primero, CFG)), 1)

    def test_getonboard(self):
        item = {"attributes": {"title": "Backend", "remote_modality": "hybrid", "countries": ["Chile"]},
                "links": {"public_url": "https://www.getonbrd.com/jobs/x"}}
        self.assertIsNone(buscar.de_getonboard(item))
        item["attributes"]["remote_modality"] = "fully_remote"
        self.assertEqual(buscar.de_getonboard(item)["lugar"], "Remoto")

    def test_alerta_linkedin(self):
        html = ('<a href="https://www.linkedin.com/comm/jobs/view/123/?x=1"><img></a>'
                '<a href="https://www.linkedin.com/comm/jobs/view/123/?x=2">Junior Full Stack Developer</a>'
                '<p>Empresa Demo · San José, Costa Rica (Híbrido)</p><a href="https://www.linkedin.com/x">Ver más</a>')
        [j] = buscar.de_alerta(html, None)
        self.assertEqual(j["titulo"], "Junior Full Stack Developer")
        self.assertEqual(j["empresa"], "Empresa Demo")
        self.assertEqual(j["url"], "https://www.linkedin.com/jobs/view/123/")


if __name__ == "__main__":
    unittest.main()
