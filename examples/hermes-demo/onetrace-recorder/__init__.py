"""onetrace's Hermes plugin, as onetrace installs it, loaded by Hermes from a plugin folder.

onetrace declares the plugin as the entry point `onetrace.hermes:register`. Hermes 0.19.0 loads an entry point and
looks for `register` on what it gets, as on a module, so the plugin does not load that way there. This folder is a
Hermes user plugin of its own name, `onetrace-recorder`; its plugin.yaml is onetrace's with only the name changed, and
the code that runs is the installed `onetrace.hermes`.
"""

from onetrace.hermes import register

__all__ = ["register"]
