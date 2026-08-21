namespace TaskApi.Models;

public enum TaskPriority
{
    Low,
    Med,
    High
}

public record TaskItem(Guid Id, string Title, bool IsDone, DateTimeOffset CreatedAt, TaskPriority Priority);
