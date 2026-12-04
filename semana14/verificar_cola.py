import argparse
import json
from cliente_pyro import repositorio

p = argparse.ArgumentParser()
p.add_argument('tipo', choices=['historial', 'validacion'])
p.add_argument('valor')
a = p.parse_args()
with repositorio() as r:
    resultado = r.historial('proyecto', a.valor) if a.tipo == 'historial' else r.consultar_validacion(a.valor)
print(json.dumps(resultado, ensure_ascii=False))

