using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using IMPluginLib;

namespace MahrGauge.Plugin.Commands
{
    /// <summary>
    /// Enumerations are 0-based: the PolyWorks CSharpCommands sample (2026) uses
    /// CmdGet(0..n-1), ParamGet(0..n-1) and ArgGet(0..n-1); value indexes inside an argument start at 1.
    /// </summary>
    internal sealed class EnumIndexer
    {
        public int ToIndex(int number, int count) => number >= 0 && number < count ? number : -1;
    }

    /// <summary>One parameter of a plug-in MSCL command (shown in the Command Reference of Inspector).</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class ParamSpec : IIMCommandParameter
    {
        private readonly object _default;

        private ParamSpec(string desc, EParameterType type, EParameterDirection dir, string possible, object defaultValue)
        {
            Desc = desc;
            Type = type;
            Dir = dir;
            Possible = possible ?? string.Empty;
            _default = defaultValue;
        }

        public string Desc { get; }
        public EParameterType Type { get; }
        public EParameterDirection Dir { get; }
        public string Possible { get; }
        public bool IsOptional => _default != null;

        public static ParamSpec In(string desc, EParameterType type, string possible = null, object defaultValue = null) =>
            new ParamSpec(desc, type, EParameterDirection.E_PARAM_DIR_IN, possible, defaultValue);

        public static ParamSpec Out(string desc, EParameterType type, string possible = null) =>
            new ParamSpec(desc, type, EParameterDirection.E_PARAM_DIR_OUT, possible, null);

        public string ParamDescGet() => Desc;
        public string ParamPossibleValuesGet() => Possible;
        public EParameterDirection ParamDirGet() => Dir;
        public EParameterType ParamTypeGet() => Type;

        // Return 1 when the parameter has a default value of that type, 0 otherwise.
        public int ParamDefaultDoubleValueGet(out double defaultValue)
        {
            defaultValue = _default is double d ? d : 0;
            return _default is double ? 1 : 0;
        }

        public int ParamDefaultIntValueGet(out int defaultValue)
        {
            defaultValue = _default is int i ? i : 0;
            return _default is int ? 1 : 0;
        }

        public int ParamDefaultStringValueGet(out string defaultValue)
        {
            defaultValue = _default as string ?? string.Empty;
            return _default is string ? 1 : 0;
        }
    }

    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class ParamEnum : IIMCommandParameterEnum
    {
        private readonly IList<ParamSpec> _params;
        private readonly EnumIndexer _indexer = new EnumIndexer();

        public ParamEnum(IList<ParamSpec> parameters) { _params = parameters; }

        public int ParamsGetNb() => _params.Count;

        public void ParamGet(int number, out IIMCommandParameter parameter)
        {
            int i = _indexer.ToIndex(number, _params.Count);
            parameter = i >= 0 ? _params[i] : null;
        }
    }

    /// <summary>
    /// Reads the arguments PolyWorks passes to Execute2. Arguments are numbered from 0;
    /// value indexes are 1-based as documented ("1 if the argument is not an array").
    /// </summary>
    internal sealed class CommandArgs
    {
        private readonly IIMCommandArgumentEnum _args;
        private readonly int _count;

        public CommandArgs(IIMCommandArgumentEnum args)
        {
            _args = args;
            try { _count = args?.ArgsGetNb() ?? 0; }
            catch (COMException) { _count = 0; }
        }

        public int Count => _count;

        private IIMCommandArgument Get(int position)
        {
            if (_args == null || position < 0 || position >= _count)
                return null;
            try
            {
                _args.ArgGet(position, out IIMCommandArgument a);
                return a;
            }
            catch (COMException) { return null; }
        }

        public bool Has(int position) => Get(position) != null;

        public string GetString(int position, string fallback)
        {
            IIMCommandArgument a = Get(position);
            if (a == null) return fallback;
            return a.ArgValueGetAsString(1, out string v) == 1 ? v : fallback;
        }

        public int GetInt(int position, int fallback)
        {
            IIMCommandArgument a = Get(position);
            if (a == null) return fallback;
            return a.ArgValueGetAsInt(1, out int v) == 1 ? v : fallback;
        }

        public IList<string> GetStrings(int position)
        {
            var list = new List<string>();
            IIMCommandArgument a = Get(position);
            if (a == null)
                return list;
            int n = a.ArgValuesGetNb();
            for (int i = 1; i <= n; i++)
                if (a.ArgValueGetAsString(i, out string v) == 1)
                    list.Add(v);
            return list;
        }

        public bool SetDouble(int position, double value)
        {
            IIMCommandArgument a = Get(position);
            return a != null && a.ArgValueSetFromDouble(1, value) == 1;
        }

        public bool SetString(int position, string value)
        {
            IIMCommandArgument a = Get(position);
            return a != null && a.ArgValueSetFromString(1, value ?? string.Empty) == 1;
        }
    }

    /// <summary>Base class for the plug-in's MSCL commands.</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public abstract class PluginCommand : IIMCommand2
    {
        protected PluginCommand(MahrGaugePlugin plugin) { Plugin = plugin; }

        protected MahrGaugePlugin Plugin { get; }

        public abstract string Name { get; }
        public abstract string Description { get; }
        public virtual string Note => string.Empty;
        /// <summary>Menu path with '\' between levels, or empty for no menu item.</summary>
        public virtual string MenuPath => string.Empty;
        public virtual IList<ParamSpec> Parameters => Array.Empty<ParamSpec>();

        internal abstract ECommandReturnCodes Run(CommandArgs args);

        private ECommandReturnCodes SafeRun(IIMCommandArgumentEnum argEnum)
        {
            var sw = System.Diagnostics.Stopwatch.StartNew();
            Plugin.Log.Write(Name + " start");
            System.Threading.Interlocked.Increment(ref Plugin.CommandDepth);
            try
            {
                ECommandReturnCodes rc = Run(new CommandArgs(argEnum));
                Plugin.Log.Write(Name + " end: " + rc + " (" + sw.ElapsedMilliseconds + " ms)");
                return rc;
            }
            catch (Exception ex)
            {
                Plugin.Log.Write(Name + " failed: " + ex);
                return ECommandReturnCodes.E_CMD_FAILED;
            }
            finally
            {
                System.Threading.Interlocked.Decrement(ref Plugin.CommandDepth);
            }
        }

        public string CmdNameGet() => Name;
        public string CmdDescGet() => Description;
        public string MenuLocationGet() => MenuPath;
        public string MenuDescGet() => Description;
        public string CmdNoteGet() => Note;
        public void CmdDeprecatedNamesGet(ref Array names) { }   // no deprecated names

        public void CmdIsObsolete(out bool isObsolete, out string supersedingCmd)
        {
            isObsolete = false;
            supersedingCmd = string.Empty;
        }

        public int Execute() => SafeRun(null) == ECommandReturnCodes.E_CMD_SUCCEEDED ? 1 : 0;

        public ECommandReturnCodes Execute2(IIMCommandArgumentEnum args) => SafeRun(args);

        public virtual ECommandReturnCodes ArgsTest(IIMCommandArgumentEnum args) => ECommandReturnCodes.E_CMD_SUCCEEDED;

        public void ParamsGet(out IIMCommandParameterEnum parameters)
        {
            parameters = Parameters.Count > 0 ? new ParamEnum(Parameters) : null;
        }
    }
}
