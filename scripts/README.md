These scripts read the S&P 500 company list from Wikipedia, add each company's annual financials from its 10-K filings on SEC EDGAR, build the datapackage and validate it.

SEC asks automated clients to name a contact in the User-Agent. Set `SEC_USER_AGENT` (for example `"Your Name you@example.com"`) before running.

They run with [GitHub Actions](https://github.com/datasets/s-and-p-500-companies-financials/actions) weekly and on each push to `main`.


# Run the scripts

## Install the dependencies
The scripts work with some python and shell scripts glued together with a Makefile.

Install the required python libraries :

    cd scripts
    pip install -r requirements.txt

You can also work on a [virtualenv](http://docs.python-guide.org/en/latest/dev/virtualenvs/) .

## Make the package and publish it
The purpose of the project is to compute the datapackage, to test it and to publish it to a git repository :

	make

## Only make the package locally and test it
If you work on the code, you might want to skip to publish step :

	make valid.txt
