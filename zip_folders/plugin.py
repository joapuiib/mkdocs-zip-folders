# Author: Jakub Andrýsek
# Email: email@kubaandrysek.cz
# Website: https://kubaandrysek.cz
# License: MIT
# GitHub: https://github.com/JakubAndrysek/mkdocs-typedoc
# PyPI: https://pypi.org/project/mkdocs-typedoc/

import fnmatch
import os
import zipfile
import tarfile
import hashlib
import logging

from mkdocs.plugins import BasePlugin
from mkdocs.config import config_options
from mkdocs.structure.files import File

log: logging.Logger = logging.getLogger("mkdocs")


class PlaceholderFile(File):
    def copy_file(self, *args, **kwargs):
        pass


class ZipFoldersPlugin(BasePlugin):
    config_scheme = (
        ('folders', config_options.Type(list, default=[])),
        ('debug', config_options.Type(bool, default=False)),
        ('hash_extension', config_options.Type(str, default='.hash')),
        ('formats', config_options.Type(list, default=['zip'])),
    )

    @staticmethod
    def _normalize_folder(entry):
        if isinstance(entry, str):
            return {'path': entry, 'include': [], 'exclude': []}
        # entry is a dict: {folder_name: {include: [...], exclude: [...]}}
        path = next(iter(entry))
        cfg = entry[path] or {}
        return {
            'path': path,
            'include': cfg.get('include', []),
            'exclude': cfg.get('exclude', []),
        }

    def on_files(self, files, config):
        formats = self.config['formats']

        for entry in self.config['folders']:
            folder = self._normalize_folder(entry)['path']
            for format_type in formats:
                if format_type == 'zip':
                    ext = '.zip'
                elif format_type == 'tar.gz':
                    ext = '.tar.gz'
                else:
                    log.warning(f"Unsupported format: {format_type}")
                    continue

                files.append(PlaceholderFile.generated(
                    config,
                    f'{folder}{ext}',
                    abs_src_path=os.path.join(config['site_dir'],
                                              f'{folder}{ext}')
                ))

    def on_post_build(self, config):
        formats = self.config['formats']

        for entry in self.config['folders']:
            folder_cfg = self._normalize_folder(entry)
            folder = folder_cfg['path']
            include = folder_cfg['include']
            exclude = folder_cfg['exclude']

            path = os.path.join(config['site_dir'], folder)
            if not os.path.exists(path):
                log.warning(f"The folder {folder} does not exist.")
                continue

            for format_type in formats:
                if format_type == 'zip':
                    ext = '.zip'
                elif format_type == 'tar.gz':
                    ext = '.tar.gz'
                else:
                    log.warning(f"Unsupported format: {format_type}")
                    continue

                archive_path = f'{path}{ext}'
                hash_path = f'{path}{ext}{self.config["hash_extension"]}'

                if os.path.exists(archive_path) and os.path.exists(hash_path):
                    with open(hash_path, 'r') as f:
                        old_hash = f.read().strip()

                    new_hash = self.hash_file(archive_path)

                    if old_hash == new_hash:
                        if self.config['debug']:
                            log.info(f"Skipping {folder}{ext} as it has not "
                                     f"changed.")
                        continue

                self.create_archive(path, format_type, self.config['debug'],
                                    include=include, exclude=exclude)

                # Compute and store new hash
                with open(hash_path, 'w') as f:
                    f.write(self.hash_file(archive_path))

        return config

    @staticmethod
    def _file_matches(rel_path, patterns):
        """Return True if rel_path matches any of the fnmatch patterns."""
        basename = os.path.basename(rel_path)
        for pattern in patterns:
            if fnmatch.fnmatch(rel_path, pattern):
                return True
            if fnmatch.fnmatch(basename, pattern):
                return True
        return False

    @staticmethod
    def _should_include(rel_path, include, exclude):
        if exclude and ZipFoldersPlugin._file_matches(rel_path, exclude):
            return False
        if include and not ZipFoldersPlugin._file_matches(rel_path, include):
            return False
        return True

    @staticmethod
    def create_archive(folder, format_type, debug=False, include=None,
                       exclude=None):
        include = include or []
        exclude = exclude or []
        if format_type == 'zip':
            ZipFoldersPlugin._create_zip(folder, debug, include, exclude)
        elif format_type == 'tar.gz':
            ZipFoldersPlugin._create_tar_gz(folder, debug, include, exclude)
        else:
            log.warning(f"Unsupported format: {format_type}")

    @staticmethod
    def _create_zip(folder, debug=False, include=None, exclude=None):
        include = include or []
        exclude = exclude or []
        zipf = zipfile.ZipFile(f'{folder}.zip', 'w', zipfile.ZIP_DEFLATED)
        for dirpath, dirnames, filenames in os.walk(folder):
            for filename in filenames:
                # Create the file path relative to the root directory
                relpath = os.path.relpath(dirpath, folder)
                file_path = os.path.join(dirpath, filename)
                arc_path = os.path.join(relpath, filename)
                if not ZipFoldersPlugin._should_include(arc_path, include,
                                                        exclude):
                    continue
                zipf.write(file_path, arcname=arc_path)
        zipf.close()

        if debug:
            log.info(f"Zipped {folder} into {folder}.zip")

    @staticmethod
    def _create_tar_gz(folder, debug=False, include=None, exclude=None):
        include = include or []
        exclude = exclude or []
        tar_path = f'{folder}.tar.gz'
        with tarfile.open(tar_path, 'w:gz') as tar:
            for dirpath, dirnames, filenames in os.walk(folder):
                for filename in filenames:
                    file_path = os.path.join(dirpath, filename)
                    # Create archive name relative to the folder
                    arcname = os.path.relpath(file_path, folder)
                    if not ZipFoldersPlugin._should_include(arcname, include, exclude):
                        continue
                    tar.add(file_path, arcname=arcname)

        if debug:
            log.info(f"Created tar.gz {folder} into {tar_path}")

    @staticmethod
    def zip_folder(folder, debug=False):
        """Deprecated: Use create_archive instead"""
        ZipFoldersPlugin._create_zip(folder, debug)

    @staticmethod
    def hash_file(filepath):
        BUF_SIZE = 65536  # Let's read stuff in 64kb chunks!
        sha256 = hashlib.sha256()

        with open(filepath, 'rb') as f:
            while True:
                data = f.read(BUF_SIZE)
                if not data:
                    break
                sha256.update(data)

        return sha256.hexdigest()
