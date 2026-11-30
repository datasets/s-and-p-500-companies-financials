all: valid.txt

# Always refetch the constituent list: it changes a few times a quarter.
List_of_S%26P_500_companies.html: FORCE
	curl -sSfL -A "DataHub core datasets (github.com/datasets/s-and-p-500-companies-financials)" -o List_of_S%26P_500_companies.html "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

../data:
	mkdir -p ../data

../data/constituents.csv: ../data List_of_S%26P_500_companies.html constituents.py
	python constituents.py

../data/constituents-financials.csv: ../data ../data/constituents.csv constituents-financials.py
	python constituents-financials.py

../data/scatter-data.csv: ../data ../data/constituents-financials.csv scatter-data.py
	python scatter-data.py

valid.txt: ../data/constituents.csv ../data/constituents-financials.csv ../data/scatter-data.csv ../datapackage.json validate.py
	python validate.py
	echo "Datapackage is valid" > valid.txt

FORCE:

.PHONY: all FORCE
