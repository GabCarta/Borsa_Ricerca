# Template per un nuovo servizio

## File

- `my_service.py`: il servizio (`SERVICE` + `run()`). È l'unico file da caricare in **Request service**.
- `prova_locale.py`: lancia i controlli e poi `run()` 3 volte con dati finti su MongoDB.
- `service_check.py`: gli stessi controlli che fa la piattaforma al caricamento (nel repo sta in `DT_factory/`).
- `README.md`: queste istruzioni.

## Prova in locale (macchina NoMachine)

```
cd ~/<repo>/DT_factory/service_template
PYTHONPATH=.. MONGO_URL=mongodb://localhost:27018 ../.venv/bin/python prova_locale.py
```

Se manca numpy:
```
../.venv/bin/pip install numpy
```

## Regole

Le controlla `service_check.py` al caricamento: se una non è rispettata, il file viene rifiutato.

- **Import permessi**: `math`, `statistics`, `datetime`, `time`, `json`, `re`, `random`, `collections`,
  `itertools`, `functools`, `numpy`, `urllib`. Sono librerie di calcolo e lettura di siti, senza accesso al sistema.
- **Vietati** `os`, `sys`, `subprocess`, `socket`, `open`, `eval`, `exec`, `getattr` e attributi con `__`:
  servirebbero a leggere file, lanciare comandi o eseguire codice nascosto sul cluster.
- **Niente cicli infiniti, thread o web server**: è la piattaforma a chiamare `run()` ogni `interval` secondi.
- **`SERVICE` con soli valori fissi** (niente calcoli o funzioni): la dashboard lo legge senza eseguire il file
  per costruire il form.
- **File al massimo 100 KB**.
- **`run()` restituisce un `dict` o `None`**: il dict viene salvato nel DT e mostrato nella pagina **Service**.
- Il servizio vede solo il database del DT a cui è aggiunto.
