#!/usr/bin/env bash
# Uruchamia całą aplikację w Dockerze. Przy pierwszym uruchomieniu tworzy plik .env z losowymi kluczami.
set -e
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  key() { openssl rand -base64 32 | tr -d '\n'; }
  sed -e "s|^MASTER_KEY=.*|MASTER_KEY=$(key)|" \
      -e "s|^MYSQL_PASSWORD=.*|MYSQL_PASSWORD=$(openssl rand -hex 16)|" \
      -e "s|^MYSQL_ROOT_PASSWORD=.*|MYSQL_ROOT_PASSWORD=$(openssl rand -hex 16)|" \
      -e "s|^ADMIN_PASSWORD=.*|ADMIN_PASSWORD=admin12345|" \
      .env.example > .env
  echo "Utworzono plik .env (login: admin, hasło: admin12345)."
fi
docker compose up -d --build
echo
echo "Gotowe. Otwórz http://localhost:8000"
echo "Pierwsze uruchomienie pobiera modele AI (ok. 600 MB), zadania ruszą po kilku minutach."
echo "Logi workera: docker compose logs -f worker"
