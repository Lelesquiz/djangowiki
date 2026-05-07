# DjangoWiki

Wiki personale basata su Django con supporto markdown esteso.

## Funzionalità

- Pagine con contenuto markdown
- Struttura ad albero con sidebar navigabile
- Cronologia revisioni e ripristino
- Upload immagini e allegati
- Grafici interattivi (Chart.js)
- Anteprima live durante la modifica

## Sintassi markdown estesa

| Sintassi | Risultato |
|----------|-----------|
| `[[slug]]` | Link a pagina wiki |
| `[[slug\|Testo]]` | Link con testo custom |
| `![[nome\|dimensione]]` | Immagine (`small`, `mid`, `large`, o `300x200`) |
| `[[file:nome\|Label]]` | Allegato scaricabile |
| `[menu:slug\|Titolo]` | Menu di navigazione |
| `[menu:slug\|Titolo\|deep]` | Menu espanso ricorsivamente |

### Grafici

Blocco ` ```chart ` con JSON:

```
```chart
{
  "type": "bar",
  "title": "Titolo",
  "datasets": [
    {
      "label": "Serie A",
      "yAxisID": "y",
      "data": [{"x": "2024-01-01", "y": 42}, {"x": "2024-02-01", "y": 38}]
    },
    {
      "label": "Serie B",
      "yAxisID": "y1",
      "data": [{"x": "2024-01-01", "y": 100}, {"x": "2024-02-01", "y": 120}]
    }
  ],
  "scales": {
    "y":  {"title": "Unità A", "position": "left"},
    "y1": {"title": "Unità B", "position": "right"}
  }
}
```​
```

Tipi supportati: `line`, `bar`, `scatter`. Parametri opzionali per dataset: `color`, `yAxisID`. Parametri globali: `height` (px), `beginAtZero`.

## Installazione

```bash
git clone git@github.com:Lelesquiz/djangowiki.git
cd djangowiki
uv sync
uv run manage.py migrate
uv run manage.py createsuperuser
uv run manage.py runserver
```

## Stack

- Python 3.13 / Django
- [python-markdown](https://python-markdown.github.io/) con estensioni custom
- [Chart.js](https://www.chartjs.org/) per i grafici
