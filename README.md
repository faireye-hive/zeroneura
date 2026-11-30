# ZeroNeura

**Zero Neural Networks — um motor conversacional simbólico, extensível e local, com foco no português brasileiro.**

ZeroNeura é um projeto experimental de inteligência conversacional sem redes neurais, pesos de modelos ou treinamento. Em vez de prever tokens, interpreta sinais linguísticos, busca conhecimento indexado em datasets, ordena candidatos e compõe respostas a partir de conteúdo cadastrado. A base pode crescer sem retreinamento.

> Versão 0.1.0 — protótipo funcional, não um substituto de propósito geral para LLMs. O dataset inicial é pequeno e original, criado para demonstrar a arquitetura.

## Objetivos

- Aproveitar datasets de conversação como conhecimento pesquisável.
- Identificar palavras-chave, expressões, intenções e negações em PT-BR.
- Responder a paráfrases, mesmo sem correspondência literal.
- Relaxar a busca gradualmente, generalizando por categorias conhecidas.
- Explicar a seleção e permitir ajustes no ranking por feedback.
- Funcionar offline, em CPU, sem dependências Python externas durante a execução.

## Instalação e execução

Requer Python 3.10+ com SQLite compilado com FTS5 (normalmente disponível nas distribuições oficiais de Python). Não precisa instalar modelos, Elasticsearch ou CUDA. Execute os comandos na raiz do projeto.

```sh
python -m zeroneura init
python -m zeroneura chat
```

Para instalar como comando (opcional, pode exigir acesso ao PyPI para ferramentas de build):

```sh
python -m pip install .
zeroneura init
zeroneura chat
```

Outros comandos:

```sh
python -m zeroneura ask "Meu PC está travando demais" --debug
python -m zeroneura import meus_dados.jsonl
python -m zeroneura --db minha_base.db init
python -m zeroneura --db minha_base.db chat --debug
python -m unittest discover -s tests -v
```

No chat: `/bom` e `/ruim` avaliam a última resposta identificável, `/novo` limpa o contexto da sessão e `/sair` encerra. O banco SQLite fica no diretório corrente por padrão. Use `--db` para escolher outro arquivo. `init` pode ser repetido: registros com o mesmo ID são atualizados e os votos são preservados.

## Arquitetura

```mermaid
flowchart TD
 A[Mensagem] --> B[Normalização e tokenização]
 B --> C[Regex de intenção e negação]
 C --> D[Palavras-chave e sinônimos]
 M[Contexto da sessão] --> D
 D --> E[SQLite FTS5: AND / OR / ancestrais]
 E --> F[Ranking: cobertura, intenção, BM25, feedback]
 F --> G{Relevância e ambiguidade}
 G -->|Alta| H[Composição de variantes]
 G -->|Parcial| I[Fatos relacionados]
 G -->|Insuficiente| J[Pedir esclarecimento]
 H --> K[Resposta]
 I --> K
 J --> K
 K --> L[Feedback persistente]
 L --> F
```

1. **Normalização:** remove acentos para busca, aplica casefold, tokeniza e identifica expressões compostas pelo maior comprimento. O texto original das respostas mantém a ortografia.
2. **Interpretação:** identifica algumas intenções por regex; stopwords não eliminam negação. A negação é atualmente um marcador global, sem análise sintática de escopo.
3. **Busca:** consulta FTS5 com AND, depois OR, depois OR com ancestrais da hierarquia de conceitos. Até 100 candidatos por consulta; os resultados são unidos antes do ranking.
4. **Ranking:** combina cobertura direta (0,52), cobertura expandida (0,18), correspondência normalizada à pergunta (0,16), intenção (0,09), BM25 transformado (até 0,05) e feedback limitado (±0,04). Perguntas exatas têm piso 0,99, e a generalização por ancestrais tem regra específica e teto 0,65. Filtros de negação, intenção social e conceitos obrigatórios antecedem o ranking. O resultado é limitado a [0,1].
5. **Decisão:** abaixo de 0,32 pede esclarecimento; abaixo de 0,58 ou em recuperação por ancestrais usa somente fatos explicitamente autorizados. Se dois resultados diferirem menos de 0,07 e o líder estiver abaixo de 0,83, pede esclarecimento. Estes limiares são heurísticos, não probabilidades calibradas.
6. **Composição:** seleciona uma variante de resposta e, quando cadastradas, abertura e conclusão. Tenta não repetir a mesma variante imediatamente. Não troca sinônimos de saída indiscriminadamente, para preservar gramática e significado.
7. **Memória:** reutiliza os conceitos da última mensagem substantiva em perguntas curtas com marcadores de continuação. Votos são persistidos no banco, limitados a ±20 por registro.

## Exemplo

```text
Você: Cara, meu PC está travando demais
ZeroNeura: Verifique os programas em execução, o espaço livre no armazenamento
           e o consumo de memória antes de decidir o que mudar.
           Qual sistema operacional você usa?

Você: notebook
ZeroNeura: Encontrei uma informação relacionada: Computadores processam dados
           e executam programas. Isso responde à sua dúvida ou você quer
           saber algo mais específico?
```

O segundo caso usa a relação `notebook → computador`, sem uma pergunta cadastrada para notebook. A resposta é um fato geral e não finge ter encontrado a solução exata. `--debug` mostra conceitos, intenção, pontuação, modo, ID e até cinco candidatos classificados.

## Criando seu dataset

O formato nativo é JSONL: cada linha contém um objeto JSON. É possível criar os dados em qualquer editor, importar novos arquivos e atualizar registros por ID. Não é necessário treinamento.

```json
{"id":"horta-01","intent":"instrucao","questions":["Como cuidar de uma horta?","Como manter minha horta saudável?"],"keywords":["horta","cuidar"],"required":["horta"],"answers":["Observe a luz disponível, a umidade do solo e as necessidades de cada espécie.","Comece escolhendo espécies adequadas ao clima e ao espaço."],"facts":["Espécies diferentes têm necessidades distintas de luz e água."],"closings":["O que você está cultivando?"]}
```

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | string | ID único e estável, obrigatório |
| `questions` | lista de strings | Exemplos de entrada, obrigatório |
| `answers` | lista de strings | Respostas completas intercambiáveis, obrigatório |
| `intent` | string | Intenção esperada, padrão `geral` |
| `keywords` | lista de strings | Conceitos adicionais indexados |
| `required` | lista de strings | Todos os conceitos devem existir na consulta expandida |
| `required_any` | lista de strings | Se preenchido, pelo menos um deve existir |
| `negative` | booleano | Se o registro admite negação; padrão `false` |
| `facts` | lista de strings | Fatos reutilizáveis em busca de baixa relevância |
| `openings` | lista de strings | Aberturas compatíveis com todas as respostas |
| `closings` | lista de strings | Encerramentos compatíveis com todas as respostas |

Intenções iniciais: `saudacao`, `agradecimento`, `instrucao`, `definicao`, `permissao`, `preferencia`, `pergunta`, `geral`. A importação valida campos essenciais e reverte todo o arquivo em caso de erro de formato. Ao editar, prefira fatos verificáveis, variantes corretas, IDs estáveis e conceitos obrigatórios que evitem respostas fora de contexto. Não importe dados privados ou conteúdo cuja licença não permita reutilização.

## Dicionário e generalização

`zeroneura/data/lexicon.json` contém `synonyms`, `parents`, `intents` e `stopwords`. As chaves canônicas dos sinônimos e da hierarquia devem ser tokens únicos normalizados, sem espaços. As variantes podem ter várias palavras. A hierarquia admite um pai por conceito e evita ciclos durante a expansão. Intenções são expressões regulares de confiança local, avaliadas na ordem declarada. Não use regex de origem desconhecida. As stopwords devem ser tokens normalizados.

Exemplo parcial de configuração (acrescente ao arquivo completo):

```json
{"synonyms":{"computador":["pc","microcomputador"]},"parents":{"notebook":"computador"},"intents":{"instrucao":["\\bcomo\\b"]},"stopwords":["o","a","de","eu"]}
```

Para usar um arquivo próprio: `python -m zeroneura --lexicon vocabulario.json chat`. Se mudar o vocabulário, reimporte **todos** os datasets usando o mesmo léxico, pois os termos indexados dependem dele.

## API Python

```python
from zeroneura import Engine, Session

bot = Engine('meu_bot.db', seed=42)
try:
    bot.load_default()
    session = Session()
    response = bot.respond('Meu PC está lento', session)
    print(response.text, response.score, response.mode)
    if response.record_id:
        bot.feedback(response.record_id, True)
finally:
    bot.close()
```

`Engine.add(record)` inclui ou atualiza um registro; `Engine.import_jsonl(path)` importa um arquivo; `Engine.respond(text, session)` retorna `Result`. `Engine` usa uma conexão SQLite local e síncrona; não compartilhe uma instância entre threads sem adaptar a implementação.

## Organização

```text
zeroneura/
├── README.md
├── pyproject.toml
├── .github/workflows/tests.yml
├── zeroneura/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── engine.py
│   ├── language.py
│   └── data/
│       ├── lexicon.json
│       └── conversations.jsonl
└── tests/test_engine.py
```

## Limitações e próximos passos

- O protótipo não aprende significado de palavras automaticamente nem produz conhecimento novo. Generaliza apenas por relações declaradas e compõe trechos já cadastrados.
- Não é um analisador sintático completo; não resolve bem polissemia, escopo da negação, ironia, erros ortográficos, raciocínio longo ou referências complexas.
- A recuperação parcial pode errar; pontuações não garantem correção. Não é adequado para decisões críticas sem revisão humana.
- O dataset de demonstração contém 12 registros. Não houve benchmark de qualidade, latência ou RAM em escala.
- Próximas versões: ranking por IDF de palavras individuais e aproximação ortográfica, morfologia PT-BR, grafo com relações tipadas e inferência entre fatos, composição com concordância gramatical, detecção de contradições, importador de datasets no formato `messages`, editor visual, feedback por contexto, avaliação com conjunto de paráfrases e benchmarks em grandes volumes. Elasticsearch pode ser avaliado se SQLite se tornar insuficiente.

## Testes, contribuições e licença

Execute `python -m unittest discover -s tests -v`. O CI incluído testa Python 3.10, 3.11 e 3.12 quando instalado no GitHub. Contribuições devem vir com exemplos e testes de regressão. A licença ainda precisa ser definida pelo mantenedor; nenhuma licença existente do repositório deve ser substituída sem autorização.
