# Safe

### This project utilizes the following:

- Containerization: Docker (Make sure to install docker locally)
- Web Framework: FastAPI
- RDBMS Database: Postgres
- NOSQL: Dynamodb
- ORM: SqlAlchemy
- Dynamo Interface: Pynamodb
- Migrations: Alembic
- Dependency Management: Poetry
- Data Validation: Pydantic

When developing locally:

- run `docker-compose up`
- When the containers for both postgres and fast api are up:
  * You can shell into the web server as follows: `docker exec -it safe_app bash`

- You must apply the migrations: `poetry run alembic upgrade head`

- Swagger APIs found at `localhost:8080/docs`
- First thing you should do is create a user in Post /api/indentiy/user

```json
{
  "first_name": "abe",
  "last_name": "brody",
  "email": "a@b.com"
}
```

- In order to pass a payload to the chat api, at Post/api/chat/ you should format as follows

```json
{
  "user_id": 1,
  "session_id": "abc",
  "model_names": [
    "Claude Sonnet 3",
    "Titan Text G1 - Express"
  ],
  "user_input": "hello, what's your name?"
}
```

response looks like this

```json
{
  "blocked_list": {
    "entities": null
  },
  "responses": {
    "4ea8d733-cfad-48e3-b5be-2caab1aedaab": {
      "response": "My name is Claude. It's nice to meet you!",
      "tokens_used": "29"
    },
    "f8a2d289-3c85-40b3-9efa-1f684afa0e79": {
      "response": " Hello, my name is Assistant. What can I help you with today?",
      "tokens_used": "29"
    }
  }
}
```

### Notes
 
- This project is configured to hot reload so code changes will be reflected instantly.

- When you want to bring down the project run `docker-compose down -v`. If you need to delete everything in docker and start over, you can subsequently go do the docker desktop and delete the images. If you're finding there is some caching still, run `docker system prune -a`.  

- If you need to create a migration, from the docker shell run: `poetry run alembic revision --autogenerate -m "Your migration message"`

- If you need to roll back a migration, from the docker shell run: `poetry run alembic downgrade (revision_id)`

- The project contains a local version of Dyanamodb which can be accessed via Pynamo.

- They Dynamodb admin page runs on port 8001.


