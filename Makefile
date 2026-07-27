.PHONY: install migrate run test lint check

install:
	pip install -r requirements.txt -r requirements-dev.txt

migrate:
	python manage.py makemigrations && python manage.py migrate

run:
	python -m daphne -b 0.0.0.0 -p 8000 config.asgi:application

test:
	pytest -q

lint:
	ruff check apps config tests

# What a deploy has to pass. `check --deploy` needs prod settings, and prod
# refuses to boot without a real key and database — these two are throwaway.
check:
	DJANGO_SETTINGS_MODULE=config.settings.prod \
	SECRET_KEY=$$(python -c 'import secrets;print(secrets.token_urlsafe(64))') \
	DATABASE_URL=postgres://x:x@localhost/x \
	ALLOWED_HOSTS=example.com \
	python manage.py check --deploy
