"""Observador: estados de participantes, efecto activo y bloqueos."""
import argparse
import json
import time
from coordinador import http, NODOS

def capturar():
    datos = {n:http(n,"/estado") for n in NODOS}
    a,b = datos.values()
    if a is not None and b is not None:
        activos = [{x["id"] for x in n["efectos"] if x["estado"]=="ACTIVA"} for n in (a,b)]
        datos["solo_repositorio"] = sorted(activos[0]-activos[1])
        datos["solo_validador"] = sorted(activos[1]-activos[0])
        datos["coinciden"] = activos[0] == activos[1]
    return datos

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--una",action="store_true")
    p.add_argument("--json",action="store_true")
    p.add_argument("--intervalo",type=float,default=1)
    a=p.parse_args()
    while True:
        print(json.dumps(capturar(),ensure_ascii=False,indent=None if a.json else 2),flush=True)
        if a.una:
            return
        time.sleep(a.intervalo)
if __name__=="__main__":
    main()
