import glob
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from datetime import datetime, timedelta
import matplotlib

from Interpolator import Interpolator

### wrf packages
from netCDF4 import Dataset
from wrf import getvar, ll_to_xy

class Source:

    """

    Base class for sources

    """

    def __init__(self, data_path: str, id: str):
        self.id = id
        self.data_path = f"{data_path}{id}/"

    @property
    def variables(self):
        raise Exception('Not implemented.')

    @property
    def time_range(self):
        raise Exception('Not implemented.')

    @property
    def optional_args(self):
        return ""

    def _variable_exists(self, variable: str):
        if variable not in self.variables:
            raise Exception(f"{variable} is not valid source. Options are {self.variables}")

    def _time_format(self, time_string: str):
        try:
            t = datetime.strptime(time_string, '%Y-%m-%d %H:%M:%S')
            return t
        except:
            raise Exception('Incorrect time string format')
            return

    def get_data(self, variable: str, min_time, max_time, **kwargs):
        raise Exception('Not implemented.')

class AWS(Source):

    @property
    def variables(self):
        return [
            'Wind Direction',
            'Wind Speed',
            'Temperature',
            'Pressure',
            'Relative Humidity',
            'Rain Accumulation',
            'Rain Duration',
            'Rain Intensity',
            'Hail Accumulation',
            'Hail Duration',
            'Hail Intensity',
            'Total Precipitation',
            'Total Hail',
        ]

    def get_data(self, variable: str, min_time, max_time):

        # set variable to iterate through times
        t = min_time

        # allocate space for file prefixes (YYYMMDD)
        file_strings = []

        while t < max_time:
            # create string from datetime object
            file_strings.append(datetime.strftime(t, '%Y%m%d'))
            # increase time by one day and repeat
            t = t + timedelta(days=1)

        max_string = datetime.strftime(max_time, '%Y%m%d')

        if max_string not in file_strings:
            # triggered when more than one file needed
            file_strings.append(max_string)

        # creat full file name by adding suffix
        suffix = '_vaisala_proc.csv' 
        file_strings = [file_string + suffix for file_string in file_strings]

        # allocate space for dataframes
        dfs = []

        for file_name in file_strings:
            # create a dataframe for each csv
            try:
                dfs.append(pd.read_csv(self.data_path + file_name))
            except:
                pass

        if len(dfs) == 0:
            raise Exception('No available data')
        # concatenate all dataframes
        df = pd.concat(tuple(dfs), ignore_index=True)

        # set dataframe to be indexed by Time
        df['Time'] = pd.to_datetime(df['Time'], errors='coerce')
        df = df.set_index('Time')
        df = df[df.index.notna()] # if 'coerce' caused bad times to
                                  # NaT, get rid!

        # filter for the min and max times 
        df = df.loc[min_time:max_time]

        # find actual column name
        for col in df.columns:
            if variable in col:
                column = col

        if len(df[column].to_numpy()) < 1:
            raise Exception('No data in interval')
            return

        return {
            'name': variable,
            'data': df[column].to_numpy(),
            'time': df.index.to_numpy(),
            'units': column.replace(variable + ' ', '')
        }
    
class WRF(Source):

    readable_to_getvar = {
        '2m Relative Humidity': ['rh2'],
        '2m Temperature': ['T2'],
        '10m Wind Speed': ['uvmet10_wspd_wdir', 0],
        '10m Wind Direction': ['uvmet10_wspd_wdir', 1],
    }

    file_prefix = {
        'wrf-northeast-atlantic-20km': 'wrfout_d01_',
        'wrf-uk-4km': 'wrfout_d02_',
        'wrf-lake-district-1300m': 'wrfout_d03_',
        'wrf-lake-district-800m': 'wrfout_d03_',
    }

    @property
    def variables(self):
        return list(WRF.readable_to_getvar.keys())

    @property
    def optional_args(self):
        return (
            "--Optional--\ninitialisation_time: str-> 'YYYY-MM-DD hh:mm:ss'\nlatitude: float\nlongitude: float\n")


    def get_data(self, variable: str, min_time, max_time, initialisation_time = None, latitude = 54.620315, longitude = -3.081758):
        # allocate space for initialisation directory name
        init_dir = None
        all_init_dirs = [path.split('/')[-1] for path in glob.glob(
            f"{self.data_path}*")]

        print(self.data_path)
        if initialisation_time:
            init_time = self._time_format(initialisation_time)
            init_dir_sub_str = datetime.strftime(init_time, '%Y%m%d')
            for dir_name in all_init_dirs:
                # check if the prescribed init time is avalailable
                if init_dir_sub_str in dir_name:
                    init_dir = dir_name
        else:
            i = 0
            t = min_time
            while i < 5 and not init_dir :
                dir_sub_str = datetime.strftime(t, '%Y%m%d')
                for dir_name in all_init_dirs:
                    # check if the prescribed init time is avalailable
                    if dir_sub_str in dir_name:
                        init_dir = dir_name
                t = t - timedelta(days=1)
                i += 1

        if init_dir:
            prefix = WRF.file_prefix[self.id]

            wrfout_filenames = [
                path.split('/')[-1] for path in glob.glob(
                    f"{self.data_path}{init_dir}/{prefix}*"
                )
            ]

            wrfout_time_strings = [
                filename.replace(prefix, '') for filename in wrfout_filenames
            ]


            wrfout_datetimes = [
                datetime.strptime(
                    time_string, '%Y-%m-%d_%H:%M:%S'
                ) for time_string in wrfout_time_strings
            ]


            wrfout_filenames = [
                f"{self.data_path}{init_dir}/{s}" for s, d in zip(
                    wrfout_filenames, 
                    wrfout_datetimes
                ) if min_time <= d <= max_time
            ]

            wrfout_filenames.sort()


            if len(wrfout_filenames) == 0:
                raise Exception('No data in time range')
                return
            
            datasets = [Dataset(filename) for filename in wrfout_filenames]
            getvar_name = WRF.readable_to_getvar[variable][0]

            if len(WRF.readable_to_getvar[variable]) == 2:
                getvar_index = WRF.readable_to_getvar[variable][1]
            else:
                getvar_index = None

            wrf_data = getvar(datasets, getvar_name, timeidx=None, method='cat')
            data = wrf_data.to_numpy()
            time = wrf_data.coords['Time'].to_numpy()

            if getvar_index != None:
                data = data[getvar_index]

            grid_reference =  ll_to_xy(datasets[0], latitude, longitude, as_int=True)

            # check that point is in domain
            if not 0 <= grid_reference[0] < np.shape(data)[1] or not 0 <= grid_reference[1] < np.shape(data)[2]:
                raise Exception('Point not in domain')
                return

            interpolator = Interpolator(grid_reference[1], grid_reference[0])
            interp_data = interpolator.interp(data)

            return {
                'name': variable,
                'data': interp_data,
                'time': time,
                'units': wrf_data.units
            }


        else:
            raise Exception('Could not locate suitable data for time range')
class _TimeSeriesData:
    
    """

    Simple interface for getting time series data

    """

    source_registry = {
        'aws': AWS,
        'wrf-northeast-atlantic-20km': WRF,
        'wrf-uk-4km': WRF,
        'wrf-lake-district-1300m': WRF,
        'wrf-lake-district-800m': WRF,
    }

    def __init__(
        self,
        data_path: str,
        readable_source_names = None, 
    ):
        self.data_path = data_path
        self.readable_source_names = readable_source_names

    def args(self, source: str):
        """ print list of arguments and type"""
        s = self._source(source)
        print(
            "--Required--\nsource: str\nvariable: str\nstart_time: str -> 'YYYY-MM-DD hh:mm:ss'\nend_time: str -> 'YYYY-MM-DD hh:mm:ss'\n" + s.optional_args
        )

    @property
    def sources(self): 
        return list(TimeSeriesData.source_registry.keys())

    def variables(self, source: str):
        self._source_exists(source)
        s = self._source(source)
        return s.variables

    def _source_exists(self, source: str):
        #data = [path.split('/')[-1] for path in glob.glob(self.data_path + '*')]
        if source not in self.sources:# or source not in data:
            raise Exception(f"{source} is not valid source. Options are {self.sources}")
            return

    def _source(self, id: str):
        self._source_exists(id)
        return TimeSeriesData.source_registry[id](self.data_path, id)

    def get_data(self, source: str, variable: str, min_time: str, max_time: str, **kwargs):
        # validity checks
        self._source_exists(source)
        s = self._source(source)
        s._variable_exists(variable)

        # get datetime objects, with validity checks
        min_time = s._time_format(min_time)
        max_time = s._time_format(max_time)
        s = self._source(source)
        return s.get_data(variable, min_time, max_time, **kwargs)

    def get_csv(self, source: str, variables: str, min_time: str, max_time: str, name = None, **kwargs):

        if type(variables) == str:
            variables = [variables]

        all_vars = {}
        for variable in variables:
            d = self.get_data(source, variable, min_time, max_time, **kwargs)
            all_vars['time'] = d['time']
            all_vars[variable + ' ' + d['units']] = d['data']

        df = pd.DataFrame(columns=all_vars.keys())

        for i in range(len(all_vars['time'])):
            df.loc[i] = [all_vars[key][i] for key in all_vars.keys()]

        if not name:
            name = 'data.csv'
        df.to_csv(name, index=False)

TimeSeriesData = _TimeSeriesData('/home/lmar/processed-data/')

