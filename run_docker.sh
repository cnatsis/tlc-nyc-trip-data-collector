#!/bin/bash

export USER_ID=$(id -u)

mkdir -p data
touch tlc_nyc_data_url_list.txt  # bind-mounted file must exist, or Docker creates a directory

docker-compose build
docker-compose up