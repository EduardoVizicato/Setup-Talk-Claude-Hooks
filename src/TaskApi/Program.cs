using System.Collections.Concurrent;
using TaskApi.Models;

var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

var tasks = new ConcurrentDictionary<Guid, TaskItem>();

app.MapGet("/tasks", () => Results.Ok(tasks.Values));

app.MapPost("/tasks", (CreateTaskRequest request) =>
{
    if (string.IsNullOrWhiteSpace(request.Title))
    {
        return Results.BadRequest(new { error = "Title is required." });
    }

    var task = new TaskItem(Guid.NewGuid(), request.Title, false, DateTimeOffset.UtcNow);
    tasks[task.Id] = task;
    return Results.Created($"/tasks/{task.Id}", task);
});

app.MapGet("/tasks/{id:guid}", (Guid id) =>
    tasks.TryGetValue(id, out var task) ? Results.Ok(task) : Results.NotFound());

app.Run();

public record CreateTaskRequest(string Title);

public partial class Program { }
