#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Author: leeyoshinari

import os
import logging.handlers
from settings import BASE_PATH, LOGGER_LEVEL, RUN_ENV


log_path = os.path.join(BASE_PATH, 'logs')
if not os.path.exists(log_path):
    os.mkdir(log_path)

log_level = {
    'DEBUG': logging.DEBUG,
    'INFO': logging.INFO,
    'WARNING': logging.WARNING,
    'ERROR': logging.ERROR,
    'CRITICAL': logging.CRITICAL
}

logger = logging.getLogger()
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(threadName)s - %(name)s[line:%(lineno)d] - %(message)s')
logger.setLevel(level=log_level.get(LOGGER_LEVEL))

file_handler = logging.handlers.TimedRotatingFileHandler(
    os.path.join(log_path, 'run.log'), when='midnight', interval=1, backupCount=15, encoding='utf-8')
file_handler.suffix = '%Y-%m-%d'
if RUN_ENV != 'prod':
    file_handler = logging.StreamHandler()
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)
