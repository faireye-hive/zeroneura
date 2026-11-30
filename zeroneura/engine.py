import json
import math
import random
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from .language import Language, NEG, normalize

@dataclass
class Session:
    concepts: set[str] = field(default_factory=set)
    last_id: str | None = None
    last_text: str = ''

@dataclass
class Result:
    text: str
    score: float = 0.0
    mode: str = 'unknown'
    record_id: str | None = None
    intent: str = 'geral'
    keywords: list[str] = field(default_factory=list)
    ranking: list[dict] = field(default_factory=list)

class Engine:
    def __init__(self, database='zeroneura.db', lexicon=None, seed=None):
        self.lang = Language(lexicon)
        self.rng = random.Random(seed)
        self.db = sqlite3.connect(database)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, payload TEXT NOT NULL, votes INTEGER NOT NULL DEFAULT 0);
        CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED, terms, tokenize='unicode61 remove_diacritics 2');
        ''')
    def close(self): self.db.close()
    def load_default(self): return self.import_jsonl(Path(__file__).parent/'data/conversations.jsonl')
    def import_jsonl(self, path):
        count = 0
        with open(path, encoding='utf-8') as f, self.db:
            for line_no,line in enumerate(f,1):
                if not line.strip(): continue
                try:
                    r = json.loads(line)
                    self.add(r, commit=False); count += 1
                except (ValueError, TypeError, KeyError) as e:
                    raise ValueError(f'{path}:{line_no}: {e}') from e
        return count
    def add(self, record, commit=True):
        if not isinstance(record, dict): raise ValueError('registro precisa ser objeto')
        for key in ('id','questions','answers'):
            if key not in record: raise ValueError(f'campo obrigatório: {key}')
        if not isinstance(record['id'],str) or not record['id'].strip(): raise ValueError('id inválido')
        for key in ('questions','answers','keywords','required','required_any','openings','closings','facts'):
            if key not in record: continue
            if not isinstance(record[key],list) or not all(isinstance(x,str) and x.strip() for x in record[key]): raise ValueError(f'{key}: lista de textos esperada')
        if not record['questions'] or not record['answers']: raise ValueError('questions e answers não podem ser vazios')
        if 'negative' in record and not isinstance(record['negative'],bool): raise ValueError('negative deve ser booleano')
        if 'intent' in record and not isinstance(record['intent'],str): raise ValueError('intent deve ser texto')
        terms = set()
        for text in record['questions'] + record.get('keywords',[]) + record.get('required',[]) + record.get('required_any',[]): terms |= self.lang.analyze(text)[0]
        self.db.execute('INSERT INTO records(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(record['id'],json.dumps(record,ensure_ascii=False)))
        self.db.execute('DELETE FROM search WHERE id=?',(record['id'],))
        self.db.execute('INSERT INTO search VALUES(?,?)',(record['id'],' '.join(sorted(terms))))
        if commit: self.db.commit()
    def feedback(self, record_id, positive):
        with self.db:
            cur = self.db.execute('UPDATE records SET votes=max(-20,min(20,votes+?)) WHERE id=?',(1 if positive else -1,record_id))
        return bool(cur.rowcount)
    def _terms(self, strings):
        return set().union(*(self.lang.analyze(s)[0] for s in strings)) if strings else set()
    def _retrieve(self, terms, operator):
        if not terms: return []
        query = (' '+operator+' ').join('"'+t.replace('"','""')+'"' for t in sorted(terms))
        return self.db.execute('SELECT r.payload,r.votes,bm25(search) AS bm FROM search JOIN records r ON r.id=search.id WHERE search MATCH ? ORDER BY bm LIMIT 100',(query,)).fetchall()
    def respond(self, text, session=None):
        session = session if session is not None else Session()
        concepts,intent,negative = self.lang.analyze(text)
        original = concepts-NEG
        current = set(original)
        # Contexto só entra em perguntas elípticas com marcador explícito.
        if len(current)<=2 and normalize(text).strip().startswith(('e ', 'e?', 'mas ', 'isso ', 'nesse caso')):
            current |= session.concepts
        expanded = self.lang.expand(current)
        candidates = {}
        for level,terms,operator in [('strict',current,'AND'),('relaxed',current,'OR'),('generalized',expanded,'OR')]:
            for row in self._retrieve(terms,operator):
                record = json.loads(row['payload']); rid=record['id']
                if rid in candidates: continue
                candidates[rid] = (record,row['votes'],row['bm'],level)
        ranked=[]
        for rid,(r,votes,bm,level) in candidates.items():
            if negative != r.get('negative',False): continue
            ri = r.get('intent','geral')
            if intent in ('saudacao','agradecimento','preferencia') and ri != intent: continue
            if ri in ('saudacao','agradecimento','preferencia') and intent != ri: continue
            needed = self._terms(r.get('required',[]))
            if not needed <= expanded: continue
            any_needed = self._terms(r.get('required_any',[]))
            if any_needed and not any_needed & expanded: continue
            kt = self._terms(r.get('keywords',[]))
            qsets = [self.lang.analyze(q)[0]-NEG for q in r['questions']]
            if not current: continue
            best=0.0
            for qs in qsets:
                target = qs|kt
                direct=len(current&target)/len(current)
                semantic=len(expanded&target)/max(1,len(expanded))
                precision=len(current&target)/max(1,len(qs))
                best=max(best, .52*direct+.18*semantic+.16*min(1,precision))
            score=best+(.09 if intent==ri else 0)+.05*(1-math.exp(-abs(bm)))+.04*math.tanh(votes/5)
            exact=any(normalize(q).strip(' ?.!,')==normalize(text).strip(' ?.!,') for q in r['questions'])
            if exact: score=max(score,.99)
            if level=='generalized':
                inherited = (expanded-current) & (kt | set().union(*qsets))
                if inherited and r.get('facts'): score=max(score,.40+.12*len(inherited)/max(1,len(current)))
                score=min(score,.65)
            ranked.append((max(0,min(1,score)),rid,r,level))
        ranked.sort(key=lambda x:(-x[0],x[1]))
        details=[{'id':rid,'score':round(score,3),'stage':stage} for score,rid,r,stage in ranked[:5]]
        def result(message,score=0,mode='unknown',rid=None):
            session.last_text=message; session.last_id=rid
            if original and intent not in ('saudacao','agradecimento'): session.concepts=set(original)
            return Result(message,round(score,3),mode,rid,intent,sorted(original),details)
        if not ranked or ranked[0][0]<.32:
            return result('Ainda não encontrei informação suficiente sobre isso. Pode explicar um pouco mais?')
        score,rid,r,stage=ranked[0]
        if len(ranked)>1 and score<.83 and score-ranked[1][0]<.07:
            return result('Encontrei mais de uma interpretação possível. O que exatamente você gostaria de saber?',score,'clarification')
        if score<.58 or stage=='generalized':
            # Respostas genéricas só podem vir de conteúdo explicitamente autorizado.
            if not r.get('facts'): return result('Encontrei um assunto relacionado, mas preciso de mais detalhes para responder.',score,'clarification')
            return result('Encontrei uma informação relacionada: '+ ' '.join(r['facts'])+' Isso responde à sua dúvida ou você quer saber algo mais específico?',score,'generalized',rid)
        answers=[a for a in r['answers'] if a not in session.last_text] or r['answers']
        parts=[self.rng.choice(r['openings']) if r.get('openings') else '',self.rng.choice(answers),self.rng.choice(r['closings']) if r.get('closings') else '']
        return result(' '.join(p for p in parts if p),score,stage,rid)
