COMPOSE = docker compose -p lab-mysql -f ../_env/compose.yaml
MYSQL = $(COMPOSE) exec -T mysql mysql --protocol=socket -uroot --batch --raw

.PHONY: up seed run reset down

up:
	$(COMPOSE) up -d --wait --wait-timeout 150
	$(MYSQL) -e "SELECT VERSION() AS mysql_version, @@server_uuid AS server_uuid; SELECT COUNT(*) AS existing_lab_schema FROM information_schema.schemata WHERE schema_name = 'lab_mysql_04';"

seed:
	$(MYSQL) --verbose < seed.sql

run:
	python3 mvcc.py $(MYSQL)

reset:
	$(MYSQL) -e "DROP DATABASE IF EXISTS lab_mysql_04; SELECT COUNT(*) AS remaining_schema FROM information_schema.schemata WHERE schema_name = 'lab_mysql_04'; SELECT @@server_uuid AS server_uuid;"

down:
	$(COMPOSE) down -v
