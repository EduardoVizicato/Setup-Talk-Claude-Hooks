using System.Net;
using System.Net.Http.Json;
using Microsoft.AspNetCore.Mvc.Testing;
using TaskApi.Models;
using Xunit;

namespace TaskApi.Tests;

public class TaskEndpointsTests : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly WebApplicationFactory<Program> _factory;

    public TaskEndpointsTests(WebApplicationFactory<Program> factory)
    {
        _factory = factory;
    }

    [Fact]
    public async Task GetTasks_ReturnsOk()
    {
        var client = _factory.CreateClient();

        var response = await client.GetAsync("/tasks");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    }

    [Fact]
    public async Task CompleteTask_SetsIsDoneTrue()
    {
        var client = _factory.CreateClient();

        // Create a task
        var createResponse = await client.PostAsJsonAsync("/tasks", new { title = "Test Task" });
        var createdTask = await createResponse.Content.ReadFromJsonAsync<TaskItem>();
        Assert.NotNull(createdTask);

        // Complete the task
        var completeResponse = await client.PostAsync($"/tasks/{createdTask.Id}/complete", null);
        var completedTask = await completeResponse.Content.ReadFromJsonAsync<TaskItem>();
        Assert.NotNull(completedTask);

        Assert.Equal(HttpStatusCode.OK, completeResponse.StatusCode);
        Assert.True(completedTask.IsDone);
    }

    [Fact]
    public async Task CompleteTask_CalledTwice_StillReturnsSuccess()
    {
        var client = _factory.CreateClient();

        // Create a task
        var createResponse = await client.PostAsJsonAsync("/tasks", new { title = "Test Task" });
        var createdTask = await createResponse.Content.ReadFromJsonAsync<TaskItem>();
        Assert.NotNull(createdTask);

        // Complete the task first time
        var completeResponse1 = await client.PostAsync($"/tasks/{createdTask.Id}/complete", null);
        var completedTask1 = await completeResponse1.Content.ReadFromJsonAsync<TaskItem>();
        Assert.NotNull(completedTask1);

        // Complete the task second time (idempotency check)
        var completeResponse2 = await client.PostAsync($"/tasks/{createdTask.Id}/complete", null);
        var completedTask2 = await completeResponse2.Content.ReadFromJsonAsync<TaskItem>();
        Assert.NotNull(completedTask2);

        Assert.Equal(HttpStatusCode.OK, completeResponse1.StatusCode);
        Assert.True(completedTask1.IsDone);
        Assert.Equal(HttpStatusCode.OK, completeResponse2.StatusCode);
        Assert.True(completedTask2.IsDone);
    }

    [Fact]
    public async Task CompleteTask_UnknownId_ReturnsNotFound()
    {
        var client = _factory.CreateClient();

        var unknownId = Guid.NewGuid();
        var response = await client.PostAsync($"/tasks/{unknownId}/complete", null);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }
}
