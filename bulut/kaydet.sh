#!/usr/bin/env bash
# Değişen veri/medya dosyalarını main'e gönderir. Uygulama da aynı dosyaları yazdığı için çakışmaya karşı
# birkaç kez pull --rebase ile dener. Medya değiştiyse web sitesi (Pages) yeniden yayınlanır: GITHUB_TOKEN ile
# yapılan push başka workflow'ları tetiklemiyor, workflow_dispatch ise tetikliyor.
set -euo pipefail
mesaj="${1:-veri güncellendi}"
git config user.name "instaotomat-bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -A veri medya istekler
if git diff --cached --quiet; then
  echo "Değişiklik yok."
  exit 0
fi
medya_degisti=0
git diff --cached --name-only | grep -q '^medya/' && medya_degisti=1
git commit -q -m "$mesaj"
for i in 1 2 3 4 5; do
  if git pull -q --rebase origin main && git push -q origin HEAD:main; then
    echo "Gönderildi."
    if [ "$medya_degisti" = 1 ]; then
      gh api -X POST "repos/$GITHUB_REPOSITORY/actions/workflows/pages.yml/dispatches" -f ref=main || true
    fi
    exit 0
  fi
  git rebase --abort 2>/dev/null || true
  sleep $((i * 7))
done
echo "::error::Veri gönderilemedi (çakışma)."
exit 1
