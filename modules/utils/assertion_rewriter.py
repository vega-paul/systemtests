import logging
import pathlib
import pkgutil
import pytest
import sys

# Register all asserts in helper functions to do useful asserts! By default, pytest only rewrites test files,
# but we want to do useful asserts in helper functions.
# This has to happen before we import any of those modules.


def get_modules(path, prefix=None):
    p = pathlib.Path(path).absolute()
    if prefix is None:
        prefix = path.parts[-1] + "."
    final_list = list(pkgutil.iter_modules([str(path)], prefix))
    dirs = [str(x) for x in p.iterdir() if x.is_dir()]
    for dir in dirs:
        temp_prefix = prefix + dir.split("/")[-1] + "."
        final_list.extend(get_modules(dir, temp_prefix))
    return final_list


current_dir = pathlib.Path(__file__).resolve().parent
assert_rewrite_files = get_modules(pathlib.Path(current_dir).parent)
for module in assert_rewrite_files:
    broken = False
    # Have to import modules.utils package, since that's where this lives. Everything else should not be imported yet.
    # assertion_rewriter module is where we are now, and thus already imported
    # modules.utils.utils is the first thing imported for system test child threads.
    # TODO: In theory, could maybe trigger child assertion_rewrite from modules.utils.__init__.py instead of
    #  module.utils.utils so that we still get benefit of assertion rewriting for modules.utils.utils on child threads,
    #  which currently we will not, and are accepting as a loss.
    exceptions = ["modules.utils", "modules.utils.utils", "modules.utils.assertion_rewriter"]
    if module.name in sys.modules and module.name not in exceptions:
        logging.error(f"{module.name} imported before assertion rewriter.")
        broken = True
    if broken:
        logging.error(
            "Import order disturbed. Must import assertion_rewriter before library modules to get improved error reporting on failures."
        )
        sys.exit(1)
assert_rewrite_files = [a.name for a in assert_rewrite_files]
pytest.register_assert_rewrite(*assert_rewrite_files)
