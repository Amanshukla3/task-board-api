"""The Swagger UI page, with a few changes of our own:

- a calendar in the date fields
- our own order of the task routes
- "Create Task" shows assigned_to only when the SUPER_ADMIN is logged in
- no sample answers, so that nobody takes them for the real answer

Swagger UI itself only has plain text boxes for dates. The small script below turns the
boxes of date, from_date and to_date into date fields of the browser (type="date").
"""

import json

from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

# The task routes are shown in this order. A route that is not in the list comes last.
TASK_ORDER = [
    "Create Task",
    "List Tasks",
    "Get Task",
    "Show Board",
    "Update Task",
    "Change Status",
    "Share Task",
    "Stop Sharing Task",
    "Delete Task",
]

# Swagger UI calls operationsSorter to compare two routes, a and b.
ORDER_SETTING = """
    operationsSorter: (a, b) => {
      const order = %s;
      const place = (route) => {
        const index = order.indexOf(route.getIn(["operation", "summary"]));
        return index === -1 ? order.length : index;
      };
      return place(a) - place(b);
    },
""" % json.dumps(TASK_ORDER)

# Below the real answer ("Server response") Swagger UI also shows a made-up sample of every
# answer. Hide the samples. The sample in the request box stays: that one is for typing.
HIDE_SAMPLES = """
<style>
.swagger-ui .responses-table:not(.live-responses-table) .model-example,
.swagger-ui .responses-table:not(.live-responses-table) .response-controls { display: none; }
</style>
"""

CALENDAR_SCRIPT = """
<style>
.swagger-ui input[type="date"] {
  width: 100%; max-width: 340px; padding: 8px 10px; font-size: 14px;
  border: 1px solid #d9d9d9; border-radius: 4px; cursor: pointer;
}
</style>
<script>
function addCalendars() {
  const boxes = 'tr[data-param-name$="date"] input:not([type="date"])';
  for (const box of document.querySelectorAll(boxes)) {
    box.type = "date";
    // Open the calendar with a click anywhere in the box, not only on the small icon.
    box.addEventListener("click", () => box.showPicker());
  }
}
// Swagger UI draws its boxes later and again and again, so look after every change.
new MutationObserver(addCalendars).observe(document.body, {childList: true, subtree: true});
</script>
"""

# This only changes what the page shows. The rule itself is in app/services/tasks.py:
# a USER who writes assigned_to by hand gets 403.
ROLE_SCRIPT = """
<script>
let fullSpec = null;     // the description of all routes, as it came from the server
let shownToken = null;   // the page was drawn for this login token ...
let shownRole = null;    // ... and for this role

async function getRole(token) {
  if (!token) return "USER";
  const headers = {Authorization: `Bearer ${token}`};
  const answer = await fetch("/api/v1/auth/me", {headers});
  return answer.ok ? (await answer.json()).user.role : "USER";
}

async function showForRole() {
  if (!fullSpec) {
    const spec = ui.specSelectors.specJson().toJS();
    if (!spec.paths) return;  // not loaded yet
    fullSpec = spec;
  }
  const readToken = () => ui.authSelectors.authorized()?.getIn(["HTTPBearer", "value"]) || "";
  const token = readToken();
  if (token === shownToken) return;
  shownToken = token;
  const role = await getRole(token);
  if (token !== readToken()) return;  // someone else logged in meanwhile
  if (role === shownRole) return;     // keep what is typed in the box already
  shownRole = role;

  const spec = structuredClone(fullSpec);
  const body = spec.paths["/api/v1/tasks"].post.requestBody.content["application/json"];
  body.examples = {[role]: body.examples[role]};
  if (role !== "SUPER_ADMIN") delete spec.components.schemas.TaskCreate.properties.assigned_to;
  ui.specActions.updateJsonSpec(spec);

  // If the box is open for typing, put the new text into it too.
  const pathMethod = ["/api/v1/tasks", "post"];
  const value = JSON.stringify(body.examples[role].value, null, 2);
  const example = {name: role, contextType: "requestBody", contextName: "requestBody"};
  ui.oas3Actions.setActiveExamplesMember({...example, pathMethod});
  ui.oas3Actions.setRequestBodyValue({value, pathMethod});
}
// Runs after every change on the page, for example after a click on Authorize.
ui.getStore().subscribe(showForRole);
</script>
"""


def swagger_page(app):
    page = get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - Swagger UI",
        swagger_ui_parameters=app.swagger_ui_parameters,
    )
    html = page.body.decode()
    html = html.replace("SwaggerUIBundle({", "SwaggerUIBundle({" + ORDER_SETTING)
    html = html.replace("</body>", f"{HIDE_SAMPLES}{CALENDAR_SCRIPT}{ROLE_SCRIPT}</body>")
    return HTMLResponse(html)
