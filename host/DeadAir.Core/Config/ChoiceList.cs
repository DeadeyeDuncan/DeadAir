namespace DeadAir.Core.Config;

public static class ChoiceList
{
    // Config is hand-editable, so a value outside the fixed choices must stay
    // selectable (and survive Save) rather than snap back to the first choice.
    public static IReadOnlyList<string> WithCurrent(
        IEnumerable<string> choices, string? current)
    {
        var items = choices.ToList();
        if (!string.IsNullOrWhiteSpace(current) &&
            !items.Contains(current, StringComparer.OrdinalIgnoreCase))
            items.Add(current);
        return items;
    }
}
