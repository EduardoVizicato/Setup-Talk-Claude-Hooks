using System.Collections.Concurrent;
using System.Text.Json.Serialization;
using TaskApi.Models;

var builder = WebApplication.CreateBuilder(args);
builder.Services.ConfigureHttpJsonOptions(options =>
    options.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
var app = builder.Build();

var tasks = new ConcurrentDictionary<Guid, TaskItem>();

app.MapGet("/tasks", () => Results.Ok(tasks.Values));

app.MapPost("/tasks", (CreateTaskRequest request) =>
{
    if (string.IsNullOrWhiteSpace(request.Title))
    {
        return Results.BadRequest(new { error = "Title is required." });
    }

    var priority = TaskPriority.Med;
    if (!string.IsNullOrWhiteSpace(request.Priority))
    {
        if (!Enum.TryParse<TaskPriority>(request.Priority, ignoreCase: true, out priority))
        {
            return Results.BadRequest(new { error = "Priority must be Low, Med, or High." });
        }
    }

    var task = new TaskItem(Guid.NewGuid(), request.Title, false, DateTimeOffset.UtcNow, priority);
    tasks[task.Id] = task;
    return Results.Created($"/tasks/{task.Id}", task);
});

app.MapGet("/tasks/{id:guid}", (Guid id) =>
    tasks.TryGetValue(id, out var task) ? Results.Ok(task) : Results.NotFound());

app.MapPost("/tasks/{id:guid}/complete", (Guid id) =>
{
    if (!tasks.TryGetValue(id, out var task))
    {
        return Results.NotFound();
    }

    var completed = task with { IsDone = true };
    tasks[id] = completed;
    return Results.Ok(completed);
});

app.Run();

public record CreateTaskRequest(string Title, string? Priority = null);

public partial class Program { }
