using System;
using System.Collections.Generic;
using System.Linq;

namespace MahrGauge.Core
{
    /// <summary>
    /// Steps through a list of objects: each gauge value goes to the current object, then the next one
    /// becomes current (like stepping through features with a U-Wave gauge).
    /// </summary>
    public sealed class MeasureSequence
    {
        private readonly List<string> _objects = new List<string>();

        public IReadOnlyList<string> Objects => _objects;
        public int Index { get; private set; }
        public bool IsActive => _objects.Count > 0;
        public bool IsDone => IsActive && Index >= _objects.Count;
        public string Current => IsActive && !IsDone ? _objects[Index] : null;

        /// <summary>Starts over with these objects (empty names removed, order kept).</summary>
        public void Start(IEnumerable<string> objects)
        {
            _objects.Clear();
            if (objects != null)
                _objects.AddRange(objects.Where(o => !string.IsNullOrWhiteSpace(o)).Select(o => o.Trim()));
            Index = 0;
        }

        public void Stop()
        {
            _objects.Clear();
            Index = 0;
        }

        /// <summary>True when the list differs from the running one (so a new selection restarts it).</summary>
        public bool IsSameList(IEnumerable<string> objects) =>
            objects != null && _objects.SequenceEqual(objects.Where(o => !string.IsNullOrWhiteSpace(o)).Select(o => o.Trim()));

        public void Next()
        {
            if (IsActive && Index < _objects.Count) Index++;
        }

        public void Back()
        {
            if (IsActive && Index > 0) Index--;
        }

        public string Describe() =>
            !IsActive ? "No objects"
            : IsDone ? $"Done: all {_objects.Count} objects measured"
            : $"Next: {Current}  ({Index + 1}/{_objects.Count})";
    }
}
