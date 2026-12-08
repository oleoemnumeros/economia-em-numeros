#!/bin/bash
# Envia o commit do robô para a main mesmo quando outro robô gravou no meio (FPM, dívidas, países, salários e o
# robô principal rodam em filas separadas e cada um grava a sua pasta): junta com a main (rebase) e tenta de novo.
# Só falha se dois robôs tiverem mexido no mesmo arquivo, que é um erro de verdade.
set -u
for t in 1 2 3 4; do
  git push && exit 0
  [ "$t" = 4 ] && break
  echo "Push recusado: outro robô gravou antes. Tentativa $t: juntando com a main e tentando de novo."
  sleep $((t * 5))
  if ! git pull --rebase; then
    git rebase --abort
    echo "::error::Conflito ao juntar com a main: dois robôs mexeram no mesmo arquivo."
    exit 1
  fi
done
echo "::error::Não consegui enviar depois de 4 tentativas."
exit 1
