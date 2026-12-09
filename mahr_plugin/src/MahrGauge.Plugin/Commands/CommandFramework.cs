using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using MahrGauge.Plugin.Interop;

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

        public int ParamDescGet(out string desc) { desc = Desc; return HResult.S_OK; }
        public int ParamPossibleValuesGet(out string possibleValues) { possibleValues = Possible; return HResult.S_OK; }
        public int ParamDirGet(out EParameterDirection dir) { dir = Dir; return HResult.S_OK; }
        public int ParamTypeGet(out EParameterType type) { type = Type; return HResult.S_OK; }

        public int ParamDefaultDoubleValueGet(out double defaultValue, out int returnVal)
        {
            defaultValue = 0; returnVal = 0;
            if (!(_default is double d)) return HResult.S_OK;
            defaultValue = d; returnVal = 1; return HResult.S_OK;
        }

        public int ParamDefaultIntValueGet(out int defaultValue, out int returnVal)
        {
            defaultValue = 0; returnVal = 0;
            if (!(_default is int i)) return HResult.S_OK;
            defaultValue = i; returnVal = 1; return HResult.S_OK;
        }

        public int ParamDefaultStringValueGet(out string defaultValue, out int returnVal)
        {
            defaultValue = string.Empty; returnVal = 0;
            if (!(_default is string s)) return HResult.S_OK;
            defaultValue = s; returnVal = 1; return HResult.S_OK;
        }
    }

    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class ParamEnum : IIMCommandParameterEnum
    {
        private readonly IList<ParamSpec> _params;
        private readonly EnumIndexer _indexer = new EnumIndexer();

        public ParamEnum(IList<ParamSpec> parameters) { _params = parameters; }

        public int ParamsGetNb(out int count) { count = _params.Count; return HResult.S_OK; }

        public int ParamGet(int number, out IIMCommandParameter parameter)
        {
            int i = _indexer.ToIndex(number, _params.Count);
            parameter = i >= 0 ? _params[i] : null;
            return parameter != null ? HResult.S_OK : HResult.S_FALSE;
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
            if (args == null || args.ArgsGetNb(out _count) != HResult.S_OK)
                _count = 0;
        }

        public int Count => _count;

        private IIMCommandArgument Get(int position)
        {
            if (_args == null || position < 0 || position >= _count)
                return null;
            return _args.ArgGet(position, out IIMCommandArgument a) == HResult.S_OK ? a : null;
        }

        public bool Has(int position) => Get(position) != null;

        public string GetString(int position, string fallback)
        {
            IIMCommandArgument a = Get(position);
            if (a == null) return fallback;
            return a.ArgValueGetAsString(1, out string v, out int ok) == HResult.S_OK && ok == 1 ? v : fallback;
        }

        public int GetInt(int position, int fallback)
        {
            IIMCommandArgument a = Get(position);
            if (a == null) return fallback;
            return a.ArgValueGetAsInt(1, out int v, out int ok) == HResult.S_OK && ok == 1 ? v : fallback;
        }

        public IList<string> GetStrings(int position)
        {
            var list = new List<string>();
            IIMCommandArgument a = Get(position);
            if (a == null || a.ArgValuesGetNb(out int n) != HResult.S_OK)
                return list;
            for (int i = 1; i <= n; i++)
                if (a.ArgValueGetAsString(i, out string v, out int ok) == HResult.S_OK && ok == 1)
                    list.Add(v);
            return list;
        }

        public bool SetDouble(int position, double value)
        {
            IIMCommandArgument a = Get(position);
            return a != null && a.ArgValueSetFromDouble(1, value, out int ok) == HResult.S_OK && ok == 1;
        }

        public bool SetString(int position, string value)
        {
            IIMCommandArgument a = Get(position);
            return a != null && a.ArgValueSetFromString(1, value ?? string.Empty, out int ok) == HResult.S_OK && ok == 1;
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
            try
            {
                return Run(new CommandArgs(argEnum));
            }
            catch (Exception ex)
            {
                Plugin.Log.Write(Name + " failed: " + ex);
                return ECommandReturnCodes.E_CMD_FAILED;
            }
        }

        public int CmdNameGet(out string name) { name = Name; return HResult.S_OK; }
        public int CmdDescGet(out string desc) { desc = Description; return HResult.S_OK; }
        public int MenuLocationGet(out string menuPath) { menuPath = MenuPath; return HResult.S_OK; }
        public int MenuDescGet(out string menuDesc) { menuDesc = Description; return HResult.S_OK; }
        public int CmdNoteGet(out string note) { note = Note; return HResult.S_OK; }
        public int CmdDeprecatedNamesGet(IntPtr names) => HResult.S_OK;

        public int CmdIsObsolete(out bool isObsolete, out string supersedingCmd)
        {
            isObsolete = false;
            supersedingCmd = string.Empty;
            return HResult.S_OK;
        }

        public int Execute(out int returnVal)
        {
            returnVal = SafeRun(null) == ECommandReturnCodes.E_CMD_SUCCEEDED ? 1 : 0;
            return HResult.S_OK;
        }

        public int Execute2(IIMCommandArgumentEnum args, out ECommandReturnCodes returnCode)
        {
            returnCode = SafeRun(args);
            return HResult.S_OK;
        }

        public virtual int ArgsTest(IIMCommandArgumentEnum args, out ECommandReturnCodes returnCode)
        {
            returnCode = ECommandReturnCodes.E_CMD_SUCCEEDED;
            return HResult.S_OK;
        }

        public int ParamsGet(out IIMCommandParameterEnum parameters)
        {
            parameters = Parameters.Count > 0 ? new ParamEnum(Parameters) : null;
            return HResult.S_OK;
        }
    }
}
