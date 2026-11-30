import json
import re
import unicodedata
from pathlib import Path

NEG = {'nao', 'nunca', 'nem', 'sem', 'jamais'}

def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))

def words(text):
    return re.findall(r'[^\W_]+', normalize(text), re.UNICODE)

class Language:
    def __init__(self, path=None):
        data = json.loads(Path(path or Path(__file__).parent/'data/lexicon.json').read_text(encoding='utf-8'))
        self.stop = set(data['stopwords']) - NEG
        self.parents = data['parents']
        self.aliases = {tuple(words(alias)): key for key, aliases in data['synonyms'].items() for alias in [key, *aliases]}
        self.max_phrase = max(map(len, self.aliases), default=1)
        self.patterns = [(intent, re.compile(p)) for intent, patterns in data['intents'].items() for p in patterns]
    def analyze(self, text):
        raw = words(text)
        concepts = []
        i = 0
        while i < len(raw):
            for n in range(min(self.max_phrase, len(raw)-i), 0, -1):
                phrase = tuple(raw[i:i+n])
                if phrase in self.aliases:
                    concepts.append(self.aliases[phrase]); i += n; break
            else:
                if raw[i] not in self.stop: concepts.append(raw[i])
                i += 1
        intent = next((name for name,p in self.patterns if p.search(normalize(text))), 'geral')
        if intent == 'geral' and '?' in text: intent = 'pergunta'
        return set(concepts), intent, bool(NEG.intersection(raw))
    def expand(self, concepts):
        # Só generaliza para ancestrais, nunca para conceitos irmãos.
        out = set(concepts)
        for concept in concepts:
            seen = {concept}
            while concept in self.parents:
                concept = self.parents[concept]
                if concept in seen: break
                seen.add(concept); out.add(concept)
        return out
