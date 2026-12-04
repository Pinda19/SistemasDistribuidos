"""Contrato serializable para operaciones asíncronas de RepoSync."""
OPERACIONES = {
    'CLONAR': 2, 'RAMA': 3, 'PUSH': 4, 'HISTORIAL': 2,
    'PUBLICAR_AUTO': 3, 'VALIDAR_REVISION': 2, 'CONSULTAR_VALIDACION': 1,
}


def argumentos(op, args):
    if op not in OPERACIONES or not isinstance(args, list) or len(args) != OPERACIONES[op]:
        raise ValueError('operacion o cantidad de argumentos invalida')
    if not all(isinstance(x, str) and x.strip() for x in args):
        raise ValueError('argumentos deben ser texto no vacio')
    args = list(args)
    if op in ('PUSH', 'VALIDAR_REVISION'):
        i = 2 if op == 'PUSH' else 1
        args[i] = int(args[i])
        if args[i] < 0:
            raise ValueError('revision/base negativa')
    return args

