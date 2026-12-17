import os
import re
import sys
sys.path.insert(0, os.path.abspath('../'))

# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = 'gcoordinator'
copyright = '2023-2026, Tomohiro TANIGUCHI'
author = 'Tomohiro TANIGUCHI'
with open(os.path.join(os.path.dirname(__file__), '..', 'pyproject.toml'), encoding='utf-8') as f:
    release = re.search(r'^version = "(.+)"', f.read(), re.M).group(1)
version = release

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = ['sphinx.ext.autodoc',
            'sphinx.ext.viewcode',
            'sphinx.ext.todo',
            'sphinx.ext.napoleon']


autodoc_member_order = 'bysource'
autodoc_typehints = 'none'      # the signatures and docstrings say the types

templates_path = ['_templates']
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store', 'make_images.py']

# Japanese translation: docs/locale/ja/LC_MESSAGES/*.po. After changing the English pages:
#   sphinx-build -b gettext docs docs/_build/gettext
#   sphinx-intl update -p docs/_build/gettext -l ja -d docs/locale
# then translate the new and fuzzy entries; check with sphinx-build -D language=ja -b html docs out
locale_dirs = ['locale/']
gettext_compact = True

# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'sphinx_rtd_theme'
html_static_path = ['_static']
html_extra_path = ['../gcoordinator/llms.txt']   # published at /llms.txt
