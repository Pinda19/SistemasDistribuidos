"""Consulta estructurada para registrar resultados reales de las corridas."""
import json
import sys
from comun import proxy, ns, nombre

def consultar(obj, metodo):
    try:
        with proxy(obj, timeout=1.5) as p:
            return getattr(p, metodo)()
    except Exception as e:
        return {"error": str(e)}

if "--lider" in sys.argv:
    try:
        with proxy("lider", timeout=1.5) as p:
            estado = {"lider": p.quien_es_lider(), "respuesta": p.atender("prueba")}
        with ns() as servidor:
            estado["nombres"] = sorted(servidor.list(prefix=nombre("")))
    except Exception as e:
        estado = {"error": str(e)}
elif "--uri" in sys.argv:
    with ns() as servidor:
        estado = {"uri": str(servidor.lookup(nombre("lider")))}
elif "--directo" in sys.argv:
    from comun import proxy_uri
    try:
        with proxy_uri(sys.argv[-1]) as p:
            estado = {"lider": p.quien_es_lider(), "respuesta": p.atender("directo")}
    except Exception as e:
        estado = {"error": str(e)}
else:
    estado = {"recurso": consultar("recurso", "estado"), "coordinador": consultar("coordinador", "estado")}
print(json.dumps(estado, ensure_ascii=True))
