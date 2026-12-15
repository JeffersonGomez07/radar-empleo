#!/usr/bin/env python3
"""Junta empleos (Get on Board, JSearch, alertas de LinkedIn), los puntúa y escribe docs/jobs.json.
Solo usa la biblioteca estándar de Python 3.10+."""
import email, imaplib, json, os, re, sys, unicodedata
import urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from html.parser import HTMLParser
from pathlib import Path

RAIZ = Path(__file__).parent
SALIDA = RAIZ / "docs" / "jobs.json"
AHORA = datetime.now(timezone.utc)


def norm(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def contiene(texto, termino):
    return re.search(r"(?<![a-z0-9])" + re.escape(norm(termino)) + r"(?![a-z0-9+#])", texto) is not None


def sin_html(t):
    return re.sub(r"<[^>]+>", " ", t or "")


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def pedir(url, params, headers=None):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params, doseq=True),
                                 headers={"User-Agent": "radar-empleos/1.0", "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r)


# ---------- Get on Board ----------
def de_getonboard(item):
    a = item.get("attributes") or {}
    comp = ((a.get("company") or {}).get("data") or {}).get("attributes") or {}
    modalidad = a.get("remote_modality") or ""
    paises = [p for p in (a.get("countries") or []) if p]
    en_cr = any("costa rica" in norm(p) for p in paises)
    # Solo lo que se puede hacer desde Costa Rica
    if modalidad != "fully_remote" and not en_cr:
        return None
    nivel = str(((a.get("seniority") or {}).get("data") or {}).get("id") or "")
    pub = a.get("published_at")
    return {
        "titulo": a.get("title"), "empresa": comp.get("name") or "",
        "lugar": "Remoto" if modalidad == "fully_remote" else "Costa Rica",
        "url": (item.get("links") or {}).get("public_url"),
        "publicado": iso(datetime.fromtimestamp(pub, timezone.utc)) if pub else None,
        "fuente": "Get on Board",
        "texto": sin_html(" ".join(str(a.get(k) or "") for k in ("description", "functions", "desirable", "projects"))),
        "nivel_alto": nivel in ("4", "5"),
    }


def getonboard(cfg):
    out, fallos = [], []
    for q in cfg["consultas_getonboard"]:
        try:
            for pagina in (1, 2, 3):
                d = pedir("https://www.getonbrd.com/api/v0/search/jobs",
                          {"query": q, "per_page": 100, "page": pagina, "expand[]": ["company"]})
                out += [j for j in map(de_getonboard, d.get("data", [])) if j]
                if pagina >= (d.get("meta") or {}).get("total_pages", 1):
                    break
        except Exception as e:
            fallos.append(e)
    if fallos and len(fallos) == len(cfg["consultas_getonboard"]):
        raise fallos[0]
    return out


# ---------- JSearch (Google for Jobs) ----------
def de_jsearch(j):
    lugar = j.get("job_location") or ", ".join(x for x in (j.get("job_city"), j.get("job_country")) if x)
    if j.get("job_is_remote"):
        lugar = f"Remoto · {lugar}" if lugar else "Remoto"
    fecha = j.get("job_posted_at_datetime_utc")
    return {
        "titulo": j.get("job_title"), "empresa": j.get("employer_name") or "", "lugar": lugar,
        "url": j.get("job_apply_link"), "publicado": fecha,
        "fuente": j.get("job_publisher") or "Google Jobs",
        "texto": j.get("job_description") or "", "nivel_alto": False,
    }


def jsearch(cfg, llave):
    out, fallos = [], []
    for q in cfg["consultas_jsearch"]:
        try:
            d = pedir("https://jsearch.p.rapidapi.com/search-v2",
                      {"query": q, "country": "cr", "date_posted": "week"},
                      {"x-rapidapi-key": llave, "x-rapidapi-host": "jsearch.p.rapidapi.com"})
            data = d.get("data") or []
            out += [de_jsearch(j) for j in (data.get("jobs", []) if isinstance(data, dict) else data)]
        except Exception as e:
            fallos.append(e)
    if fallos and len(fallos) == len(cfg["consultas_jsearch"]):
        raise fallos[0]
    return out


# ---------- Alertas de LinkedIn por correo ----------
class Enlaces(HTMLParser):
    """Agrupa los textos de cada oferta: todo enlace /jobs/view/<id> con su título,
    y el texto que le sigue (normalmente 'Empresa · Lugar')."""
    def __init__(self):
        super().__init__()
        self.ofertas, self.actual, self.dentro = {}, None, False

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        m = re.search(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?]*-)?(\d+)", dict(attrs).get("href") or "")
        if m:
            self.actual, self.dentro = m.group(1), True
            self.ofertas.setdefault(self.actual, {"enlace": [], "despues": []})
        else:
            self.actual, self.dentro = None, False

    def handle_endtag(self, tag):
        if tag == "a":
            self.dentro = False

    def handle_data(self, data):
        t = " ".join(data.split())
        if t and self.actual:
            o = self.ofertas[self.actual]
            o["enlace" if self.dentro else "despues"].append(t)


def de_alerta(html, fecha):
    p = Enlaces()
    p.feed(html)
    out = []
    for jid, o in p.ofertas.items():
        textos = o["enlace"] + o["despues"]
        if not o["enlace"]:
            continue
        titulo = o["enlace"][0]
        detalle = next((t for t in textos[1:] if "·" in t), "")
        empresa, _, lugar = (x.strip() for x in detalle.partition("·"))
        out.append({"titulo": titulo, "empresa": empresa, "lugar": lugar,
                    "url": f"https://www.linkedin.com/jobs/view/{jid}/", "publicado": fecha,
                    "fuente": "LinkedIn", "texto": "", "nivel_alto": False})
    return out


def linkedin(usuario, clave):
    out = []
    with imaplib.IMAP4_SSL("imap.gmail.com") as m:
        m.login(usuario, clave)
        m.select("INBOX", readonly=True)
        desde = (AHORA - timedelta(days=7)).strftime("%d-%b-%Y")
        _, ids = m.search(None, f'(FROM "linkedin.com" SINCE {desde})')
        for i in ids[0].split():
            _, datos = m.fetch(i, "(BODY.PEEK[])")
            msg = email.message_from_bytes(datos[0][1])
            remitente = str(make_header(decode_header(msg.get("From", ""))))
            if not re.search(r"@(?:[\w-]+\.)*linkedin\.com>?\s*$", remitente):
                continue
            try:
                fecha = iso(email.utils.parsedate_to_datetime(msg["Date"]))
            except (TypeError, ValueError):
                fecha = None
            for parte in msg.walk():
                if parte.get_content_type() == "text/html":
                    html = parte.get_payload(decode=True).decode(parte.get_content_charset() or "utf-8", "replace")
                    out += de_alerta(html, fecha)
    return out


# ---------- Puntaje ----------
def puntuar(job, cfg):
    """Devuelve (puntaje, habilidades) o None si el puesto no sirve."""
    titulo, texto = norm(job["titulo"]), norm(job["titulo"] + " " + job["texto"])
    if job.get("nivel_alto") or any(contiene(titulo, p) for p in cfg["nivel_excluir"]):
        return None
    if not any(contiene(titulo, p) for p in cfg["puestos_titulo"]):
        return None
    halladas = [h for h in cfg["habilidades"] if contiene(texto, h)]
    pts = 5 + sum(cfg["habilidades"][h] for h in halladas)
    pts += sum(cfg["habilidades"][h] for h in halladas if contiene(titulo, h))
    if any(contiene(titulo, p) for p in cfg["nivel_bueno"]):
        pts += 8
    anios = [int(n) for n in re.findall(r"(\d{1,2})\s*\+?\s*(?:years|anos)\b(?:\s+\w+){0,3}?\s+(?:experience|experiencia)", texto)]
    if anios and max(anios) >= 4:
        pts -= 8
    return pts, halladas


def procesar(nuevos, previos, cfg):
    """Une lo nuevo con lo anterior, sin duplicados, y descarta lo viejo."""
    clave = lambda j: (norm(j["titulo"]).strip(), norm(j["empresa"]).strip()) if j["empresa"] else j["url"]
    jobs = {clave(j): j for j in previos}
    urls = {j["url"] for j in previos}
    for j in nuevos:
        if not j.get("titulo") or not str(j.get("url") or "").startswith("https://"):
            continue
        r = puntuar(j, cfg)
        if not r or r[0] < cfg["puntaje_minimo"]:
            continue
        k = clave(j)
        if k in jobs or j["url"] in urls:
            continue
        urls.add(j["url"])
        jobs[k] = {c: j[c] for c in ("titulo", "empresa", "lugar", "url", "publicado", "fuente")} | {
            "puntaje": r[0], "habilidades": r[1], "visto": iso(AHORA)}
    limite = iso(AHORA - timedelta(days=cfg["dias_maximos"]))
    vivos = [j for j in jobs.values() if (j.get("publicado") or j["visto"]) >= limite]
    return sorted(vivos, key=lambda j: (j.get("publicado") or j["visto"], j["puntaje"]), reverse=True)


def main():
    cfg = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    previo = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}
    ultimo_js = previo.get("ultimo_jsearch")
    nuevos, estado = [], {}

    fuentes = {"Get on Board": lambda: getonboard(cfg)}
    llave = os.getenv("RAPIDAPI_KEY")
    if not llave:
        estado["JSearch"] = "sin configurar"
    elif ultimo_js and AHORA - datetime.fromisoformat(ultimo_js) < timedelta(hours=22):
        estado["JSearch"] = "en espera (1 vez al día para no gastar la cuota)"
    else:
        fuentes["JSearch"] = lambda: jsearch(cfg, llave)
    usuario, clave = os.getenv("GMAIL_USER"), os.getenv("GMAIL_APP_PASSWORD")
    if usuario and clave:
        fuentes["Alertas LinkedIn"] = lambda: linkedin(usuario, clave)
    else:
        estado["Alertas LinkedIn"] = "sin configurar"

    bien = 0
    for nombre, f in fuentes.items():
        try:
            r = f()
            nuevos += r
            estado[nombre] = f"{len(r)} resultados"
            bien += 1
            if nombre == "JSearch":
                ultimo_js = iso(AHORA)
        except Exception as e:
            # Sin detalles en el archivo público
            estado[nombre] = f"falló ({type(e).__name__})"
            print(f"{nombre}: {e}", file=sys.stderr)

    jobs = procesar(nuevos, previo.get("empleos", []), cfg)
    SALIDA.write_text(json.dumps({"actualizado": iso(AHORA), "ultimo_jsearch": ultimo_js,
                                  "fuentes": estado, "empleos": jobs}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(jobs)} empleos guardados. {estado}")
    if not bien:
        sys.exit("Ninguna fuente respondió.")


if __name__ == "__main__":
    main()
