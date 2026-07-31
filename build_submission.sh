#!/usr/bin/env bash
# Empacota o agente para submissão no Kaggle PTCG AI Battle Challenge.
#
# Uso:
#   CG_LIB_PATH=/caminho/para/cg bash build_submission.sh
#
# O arquivo submission.tar.gz resultante contém:
#   main.py, deck.csv, cg/ (engine oficial)

set -euo pipefail

AGENT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUT_FILE="${AGENT_DIR}/submission.tar.gz"
CG_LIB_PATH="${CG_LIB_PATH:-${AGENT_DIR}/cg}"

echo "=== PTCG Agent — Build Submission ==="
echo "  Agent dir : ${AGENT_DIR}"
echo "  CG engine : ${CG_LIB_PATH}"
echo "  Output    : ${OUT_FILE}"
echo ""

# Verifica se os arquivos obrigatórios existem
for f in "${AGENT_DIR}/main.py" "${AGENT_DIR}/deck.csv"; do
    if [[ ! -f "$f" ]]; then
        echo "ERRO: arquivo obrigatório não encontrado: $f"
        exit 1
    fi
done

# Verifica se o engine cg existe
if [[ ! -d "${CG_LIB_PATH}" ]]; then
    echo "AVISO: pasta cg/ não encontrada em ${CG_LIB_PATH}"
    echo "       Baixe o SDK oficial do Kaggle e coloque em ./cg/"
    echo "       https://www.kaggle.com/competitions/pokemon-tcg-ai-battle"
    echo ""
    echo "       Criando submission SEM o engine (não funciona no Kaggle)..."
    tar -czf "${OUT_FILE}" -C "${AGENT_DIR}" main.py deck.csv mcts.py
else
    CG_PARENT="$(dirname "${CG_LIB_PATH}")"
    CG_NAME="$(basename "${CG_LIB_PATH}")"
    tar -czf "${OUT_FILE}" \
        -C "${AGENT_DIR}" main.py deck.csv mcts.py \
        -C "${CG_PARENT}" "${CG_NAME}"
fi

SIZE=$(du -sh "${OUT_FILE}" | cut -f1)
echo "  Submission criada: ${OUT_FILE} (${SIZE})"
echo ""
echo "  Próximos passos:"
echo "  1. Faça login no Kaggle"
echo "  2. Acesse: https://www.kaggle.com/competitions/pokemon-tcg-ai-battle"
echo "  3. Vá em 'Submit Prediction' e envie o arquivo submission.tar.gz"
echo "  4. Limite: 5 submissões/dia | 2 mais recentes são pontuadas"
echo ""
echo "=== Build concluído com sucesso! ==="
