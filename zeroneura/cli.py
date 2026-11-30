import argparse
import json
from dataclasses import asdict
from .engine import Engine, Session

def main():
    parser=argparse.ArgumentParser(description='ZeroNeura — conversação simbólica')
    parser.add_argument('--db',default='zeroneura.db')
    parser.add_argument('--lexicon',help='Dicionário JSON alternativo')
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('init',help='Importa dataset de demonstração')
    imp=sub.add_parser('import',help='Importa JSONL'); imp.add_argument('file')
    ask=sub.add_parser('ask',help='Consulta única'); ask.add_argument('message'); ask.add_argument('--debug',action='store_true')
    chat=sub.add_parser('chat',help='Sessão interativa'); chat.add_argument('--debug',action='store_true')
    args=parser.parse_args()
    engine=Engine(args.db,args.lexicon)
    try:
        if args.command=='init': print(f'{engine.load_default()} registros importados.')
        elif args.command=='import': print(f'{engine.import_jsonl(args.file)} registros importados.')
        elif args.command=='ask':
            r=engine.respond(args.message); print(json.dumps(asdict(r),ensure_ascii=False,indent=2) if args.debug else r.text)
        else:
            s=Session(); print('ZeroNeura | /sair, /novo, /bom, /ruim')
            while True:
                try: text=input('Você: ').strip()
                except (EOFError,KeyboardInterrupt): print(); break
                if text=='/sair': break
                if text=='/novo': s=Session(); print('Contexto reiniciado.'); continue
                if text in ('/bom','/ruim'):
                    print('Feedback registrado.' if s.last_id and engine.feedback(s.last_id,text=='/bom') else 'Nenhuma resposta avaliável.'); continue
                if not text: continue
                r=engine.respond(text,s); print('ZeroNeura:',r.text)
                if args.debug: print(json.dumps(asdict(r),ensure_ascii=False))
    finally: engine.close()
