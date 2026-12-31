# API guide

Every rule of the API in one place. Back to the [README](../README.md).

## Try it in Swagger

1. Run `POST /auth/login` as the SUPER_ADMIN and copy the `access_token`.
2. Click **Authorize**, paste the token, click **Authorize** again.
3. `POST /users`: create Aman.
   `{"name": "Aman", "email": "aman@gmail.com", "password": "CHOOSE_A_PASSWORD"}`
4. `POST /tasks`: give Aman a task. Without `assigned_to` it would be your own task. Swagger
   shows `assigned_to` only when the SUPER_ADMIN is logged in.
   `{"title": "Create the update API", "assigned_to": "Aman"}`
5. Log in as Aman, authorize with that token, and run `PATCH /tasks/{task_id}/status` with
   `{"status": 2}`.
6. Log in as the SUPER_ADMIN again and run `GET /tasks/board`. For one person only, write
   `Aman` in `assigned_to`.

A user can always be chosen by name, email or id. A token works for 30 minutes.

## Who may do what

| Action | SUPER_ADMIN | USER |
|---|---|---|
| Create, see, update, delete users | Yes | No |
| Create a task for yourself | Yes | Yes |
| Create a task for someone else | Yes | No |
| See tasks and the board | All | Only their own |
| Share a task with another user, stop sharing it | All | Only their own |
| Look at a task that someone has shared | All | Yes |
| Write a comment under a task | All | Own and shared tasks |
| Read comments | All | On their own task all of them, on a shared task only those they wrote |
| Change a comment | Only their own | Only their own |
| Delete a comment | All | Only their own |
| Change a task that someone has shared | All | Only with the permission `EDIT` |
| Update title and description | All | Only their own |
| Change the status | All | Only their own |
| Assign a task to someone | Yes | No |
| Delete a task | Yes | No |

## Rules

- There is exactly one SUPER_ADMIN. It is made with a script on your own PC, never through
  the API, and PostgreSQL itself refuses a second one. It always has the fixed id 1.
- The answer of the login shows `user_id`, `name`, `email` and `role`.
- There is no public sign up.
- A password needs 8 to 128 characters with a capital letter, a small letter, a number and a
  special character.
- An email must end with `@gmail.com`, `@hotmail.com`, `@outlook.com`, `@yahoo.com`,
  `@yahoo.in`, `@yahoo.co.in` or `@yahoo.com.in`. The list is `ALLOWED_EMAIL_DOMAINS` in `app/schemas.py`.
- A USER who asks for the tasks of someone else gets 403 "You are not authorized ...", also
  when they write the name of that person in `search`.
- A task is shared with `VIEW` (only look) or `EDIT` (also change the title, the description and
  the status). Sharing it further, assigning it and deleting it are not possible with `EDIT`.
- When a user is deleted, their tasks stay on the board without a person.
- A deleted task disappears from the API, but its row stays in the table with the time in
  `deleted_at` (soft delete). `updated_by` says who deleted it. Comments work the same way.
- Every task shows in `shared_with` everybody it is shared with, and `total_shared_with` says
  how many people that are.
- Every task shows its newest 10 comments in `comments`, with the person who wrote each one.
  `total_comments` says how many there are, and `GET /tasks/{task_id}/comments` shows all.
- The answer for a user has the object `user` (id, name, email, role).
- Every user, task and comment ends with `created_by`, `created_at`, `updated_by` and
  `updated_at`. When one person did both, that person is shown only once, in
  `created_and_updated_by`.
- A person is shown everywhere with `id`, `email` and `name`, never with the password or a token.

## Routes

All routes start with `/api/v1`.

| Route | What it does |
|---|---|
| `POST /auth/login`, `GET /auth/me` | Log in, show who is logged in |
| `POST /users`, `GET /users` | Create and list users |
| `GET`, `PATCH`, `DELETE /users/{user}` | Show, change, delete one user |
| `POST /tasks` | Create a task for yourself. With `assigned_to` for someone else (SUPER_ADMIN only) |
| `GET /tasks` | List tasks (filters: `list_type`, `status` and the filters below) |
| `GET /tasks/board` | All five columns with their tasks (same filters, without `status`) |
| `GET`, `PATCH`, `DELETE /tasks/{task_id}` | Show, change, delete one task |
| `PATCH /tasks/{task_id}/status` | Move a task to another column, with its number |
| `POST /tasks/{task_id}/share` | Share a task: `{"share_with": "Atulya", "permission": "VIEW"}`. Again with `EDIT` changes the permission |
| `DELETE /tasks/{task_id}/share/{user}` | Stop sharing it with this user |
| `POST`, `GET /tasks/{task_id}/comments` | Write and read comments: `{"comment": "Please add a date"}` |
| `PATCH`, `DELETE /tasks/{task_id}/comments/{comment_id}` | Change your comment, delete a comment (soft delete) |
| `GET /health` | Is the API running and PostgreSQL reachable? |

## Filters

They work in `GET /tasks` and `GET /tasks/board`, and can be combined. `GET /tasks` also has `status`
and `list_type`, a dropdown:

| `list_type` | A USER sees | The SUPER_ADMIN sees |
|---|---|---|
| empty | Own and shared tasks together | All tasks |
| `TASKS` | Only their own tasks | All tasks |
| `SHARED_TASKS` | Only tasks that others shared with them | Every shared task: who shared it with whom |

Every list shows 10 rows on a page: `GET /tasks`, `GET /users` and the comments. On the
board every column shows 10 tasks. Write `2` in `page` for the next 10. The answer says `page`,
`total_pages` and `total_tasks` (or `total_users`, `total_comments`), and the rows are in `items`. The newest task comes first.

A status is a number everywhere, in the table, the requests and the answers:
1 = TODO, 2 = IN_PROGRESS, 3 = DEV_COMPLETED, 4 = IN_TESTING, 5 = DONE.

| Filter | Example | Shows |
|---|---|---|
| `date` | `2026-12-29` | Tasks created on this day |
| `from_date`, `to_date` | `2026-12-01`, `2026-12-31` | Tasks created from the first to the last day. One of them alone works too |
| `search` | `fastapi` | Tasks with these words in the title, description, status or the names of the people |
| `assigned_to` | `Aman` | Tasks of one person |

Click a date field in Swagger to open a calendar. A date means a day in India.
