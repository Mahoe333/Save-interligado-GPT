# SaveBridge

Ferramenta para investigar e, futuramente, sincronizar saves entre jogos Android recompilados e as versões correspondentes na Steam para Windows.

## Estado atual

### 0.1 — Inventário Steam
Protótipo que deteta bibliotecas Steam, lê manifestos `appmanifest_*.acf` e exporta nome, App ID e diretório de instalação para JSON/CSV.

### 0.2 — Scanner de possíveis saves
Scanner read-only que usa o JSON da versão 0.1 para procurar ficheiros candidatos em localizações comuns do Windows e na estrutura Steam Cloud userdata. Produz relatórios JSON e CSV com metadados e hash SHA-256.

**Atenção:** os candidatos encontrados ainda não são saves confirmados. Esta versão não sincroniza nem converte ficheiros.

## Executar o scanner 0.2

1. Coloque `savebridge-steam-library.json` na raiz desta pasta (ou indique o caminho completo).
2. Execute `run_scan.bat`.
3. Consulte `savebridge-scan-results.json` e `savebridge-scan-results.csv`.

Requisitos: Windows 10/11 e Python 3.11+. O scanner 0.2 utiliza apenas a biblioteca padrão.

## Segurança

O scanner não modifica ficheiros dos jogos. Apenas lê candidatos e cria os relatórios. Não execute sincronizações manuais com base num resultado sem confirmar primeiro a origem e o formato do save.

## Próximas etapas

- 0.3: confirmar manualmente os candidatos e criar perfis por jogo.
- 0.4: componente Android e comunicação local autenticada.
- 0.5: sincronização direta com backups e validação.
- Conversores/adaptadores: apenas após análise do formato real de cada jogo.
