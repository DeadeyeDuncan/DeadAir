using DeadAir.Core.Config;

namespace DeadAir.Core.Tests;

public class ChoiceListTests
{
    private static readonly string[] Choices =
    { "RControl", "RAlt", "CapsLock", "F13", "Scroll", "Pause" };

    [Fact]
    public void WithCurrent_HandEditedKey_IsAppendedSoSaveKeepsIt()
    {
        // A config key outside the fixed choices must survive the settings
        // round-trip instead of snapping back to the first choice.
        Assert.Equal(
            new[] { "RControl", "RAlt", "CapsLock", "F13", "Scroll", "Pause", "F14" },
            ChoiceList.WithCurrent(Choices, "F14"));
    }

    [Theory]
    [InlineData("F13")]
    [InlineData("capslock")]
    [InlineData("RCONTROL")]
    public void WithCurrent_KnownKeyAnyCase_IsNotDuplicated(string current)
    {
        Assert.Equal(Choices, ChoiceList.WithCurrent(Choices, current));
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("   ")]
    public void WithCurrent_BlankKey_AddsNothing(string? current)
    {
        Assert.Equal(Choices, ChoiceList.WithCurrent(Choices, current));
    }

    [Fact]
    public void WithCurrent_DoesNotMutateTheChoices()
    {
        var choices = Choices.ToArray();
        _ = ChoiceList.WithCurrent(choices, "F14");
        Assert.Equal(Choices, choices);
    }
}
