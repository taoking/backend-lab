COMPOSE = docker compose -p lab-mysql -f ../_env/compose.yaml
MYSQL = $(COMPOSE) exec -T mysql mysql --protocol=socket -uroot --batch --raw

.PHONY: up seed run reset down

up:
	$(COMPOSE) up -d --wait --wait-timeout 150
	$(MYSQL) -e "SELECT VERSION() AS mysql_version, @@server_uuid AS server_uuid; SELECT COUNT(*) AS existing_lab_schema FROM information_schema.schemata WHERE schema_name = 'lab_mysql_02';"

seed:
	$(MYSQL) --verbose < seed.sql

run:
	$(MYSQL) -vvv lab_mysql_02 < queries.sql

reset:
	$(MYSQL) -e "DROP DATABASE IF EXISTS lab_mysql_02; SELECT COUNT(*) AS remaining_schema FROM information_schema.schemata WHERE schema_name = 'lab_mysql_02'; SELECT @@server_uuid AS server_uuid;"

down:
	$(COMPOSE) down -v
