name = "farm-ez-api"
main = "app/main.py"
compatibility_date = "2024-12-01"
compatibility_flags = ["nodejs_compat"]

[vars]
GEMINI_API_KEY = ""
ENVIRONMENT = "production"
SECRET_KEY = ""

[[d1_databases]]
binding = "DB"
database_name = "farm-ez-chat"
database_id = "d1_db_id"

[[kv_namespaces]]
binding = "SESSIONS"
id = "kv_ns_id"

[assets]
directory = "./frontend/dist"
binding = "ASSETS"

[observability]
enabled = true