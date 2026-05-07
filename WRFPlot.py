import glob
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from datetime import datetime, timedelta
import matplotlib

from netCDF4 import Dataset
from wrf import getvar, get_cartopy, latlon_coords, ll_to_xy, CoordPair, vertcross, to_np
from cartopy import crs

from Interpolator import Interpolator


class WRFBase:

    """
    A base class that enables children to access WRF data
    using some standard methods.
    """

    readable_to_getvar = {
        '2m Relative Humidity': ['rh2'],
        '2m Temperature': ['T2'],
        '10m Wind Speed': ['uvmet10_wspd_wdir', 0],
        '10m Wind Direction': ['uvmet10_wspd_wdir', 1],
        'Wind Speed': ['uvmet_wspd_wdir', 0],
        'Wind Direction': ['uvmet_wspd_wdir', 1],
        'Temperature': ['tc'],
        'Relative Humidity': ['rh'],
        'PotentialTemperature': ['theta'],
        'Pressure': ['pressure'],
        'Height': ['z'],
        'Terrain': ['ter'],
        'Skin Temperature': ['TSK']
    }

    domain_to_directory = {
        'Northeast Atlantic 4km': 'wrf-northeast-atlantic-20km',
        'UK 4km': 'wrf-uk-4km',
        'Lake District 1300m': 'wrf-lake-district-1300m',
        'Lake District 800m': 'wrf-lake-district-800m',

    }

    file_prefix = {
        'Northeast Atlantic 4km': 'wrfout_d01_',
        'UK 4km': 'wrfout_d02_',
        'Lake District 1300m': 'wrfout_d03_',
        'Lake District 800m': 'wrfout_d03_',
    }


    def __init__(self, data_path: str):
        self.data_path = data_path

    @property
    def domains(self):
        return list(WRFBase.domain_to_directory.keys())

    @property
    def sources(self):
        return list(WRFBase.domain_to_directory.keys())

    @property
    def variables(self):
        return list(WRFBase.readable_to_getvar.keys())

    def _get_wrfout_dataset(self, domain: str, variable: str, time, initialisation_time = None):

        # allocate space for initialisation directory name
        init_dir = None
        data_path = f"{self.data_path}{WRFBase.domain_to_directory[domain]}/"
        all_init_dirs = [path.split('/')[-1] for path in glob.glob(
            f"{data_path}*")]

        if initialisation_time:
            init_time = self._time_format(initialisation_time)
            init_dir_sub_str = datetime.strftime(init_time, '%Y%m%d')
            for dir_name in all_init_dirs:
                # check if the prescribed init time is avalailable
                if init_dir_sub_str in dir_name:
                    init_dir = dir_name
        else:
            i = 0
            t = time
            while i < 3 and not init_dir :
                dir_sub_str = datetime.strftime(t, '%Y%m%d')
                for dir_name in all_init_dirs:
                    # check if the prescribed init time is avalailable
                    if dir_sub_str in dir_name:
                        init_dir = dir_name
                t = t - timedelta(days=1)
                i += 1

        if init_dir:


            filename = f"{data_path}{init_dir}/{WRFBase.file_prefix[domain]}{datetime.strftime(time, '%Y-%m-%d_%H:%M:%S')}"
            
            return Dataset(filename)
        else:
            raise Exception('Could not locate suitable data for given time')
            return

    def _getvar(self, dataset, variable, units):
        getvar_name = WRFBase.readable_to_getvar[variable][0]
        if len(WRFBase.readable_to_getvar[variable]) == 2:
            getvar_index = WRFBase.readable_to_getvar[variable][1]
        else:
            getvar_index = None

        data = getvar(dataset, getvar_name, units)

        if getvar_index != None:
            subset = data.copy()
            #subset = subset.drop_vars('wspd_wdir')
            data = subset.isel(wspd_wdir=getvar_index)
            data.attrs['description'] = ['wind speed', 'wind direction'][getvar_index]

        return data


    def get_data(self, domain: str, variable: str, time, initialisation_time = None, units = None):
        dataset = self._get_wrfout_dataset(domain, variable,time, initialisation_time)
        return self._getvar(dataset, variable, units)


class WRFPlot(WRFBase):

    vertical_to_getvar = {
        'Height': 'z',
        'Pressure': 'pressure',
    }

    @property
    def verticals(self):
        return list(WRFPlot.vertical_to_getvar.keys())

    def plot(self,
        domain: str,
        variable: str,
        time: str,
        initialisation_time = None,
        units = None,
        levels = None,
        vertical = None,
        topography = None,
        **kwargs
    ):
        time = self._time_format(time)
        if initialisation_time: 
            initialisation_time = self._time_format(initialisation_time)
        data = self.get_data(
            domain,
            variable,
            time,
            initialisation_time=initialisation_time,
            units=units,
        )

        if vertical:
            kwargs['vertical data'] = self.get_data(
                domain,
                vertical,
                time,
                initialisation_time=initialisation_time,
                units=units,
            )

        if topography:
            kwargs['topography data'] = self.get_data(
                domain,
                'Terrain',
                time,
                initialisation_time=initialisation_time,
                units=units,
            )            

        dataset = self._get_wrfout_dataset(domain, variable,time, initialisation_time)
        self._plot(data, units, levels, dataset=dataset, **kwargs)
        
    def _time_format(self, time_string: str):
        try:
            t = datetime.strptime(time_string, '%Y-%m-%d %H:%M:%S')
            return t
        except:
            raise Exception('Incorrect time string format')
            return

    def _plot(self, data, units, levels, **kwargs):
        raise Exception('Not defined')

class ContourPlot(WRFPlot):

    def _plot(self, data, units, levels, **kwargs):
        cart_proj = get_cartopy(data)
        lats, lons = latlon_coords(data)

        # Create a figure and axes object
        fig = plt.figure(figsize=(10,10))


        # Set map projection with cart_proj
        ax = plt.axes(projection=cart_proj)

        # Add coastline features to axes object
        ax.coastlines(linewidth=0.5)

        # Add features to the map like contour lines
        # Set contour levels

        if type(levels) == 'NoneType':
            min_level = np.floor(np.min(np.array(data)))
            max_level = np.ceil(np.max(np.array(data)))
            levels = np.linspace(min_level, max_level, 10)

       
        # Add filled contour lines
        plt.contourf(lons,
                    lats,
                    data,
                    levels=levels,
                    transform=crs.PlateCarree(),
                    cmap='viridis')

        # Add colorbar
        plt.colorbar(ax=ax, shrink=0.7, label=f"{data.description.capitalize()} [{data.units}]")

        if 'outline' in list(kwargs.keys()):
            # Add contour lines
            plt.contour(lons,
                lats,
                data,
                levels=levels,
                colors='k',
                transform=crs.PlateCarree())

        if 'topography data' in list(kwargs.keys()):
            plt.contour(lons,
                    lats,
                    kwargs['topography data'],
                    levels=np.arange(0,1500,25),
                    colors='k',
                    linestyles='dotted',
                    linewidths=0.5,
                    transform=crs.PlateCarree())

        if 'waypoint' in list(kwargs.keys()):
            plt.text(-3.0813, 54.6211, 'B',transform=crs.PlateCarree(), color='Blue')


        # Manually set extent of map projection
        if 'extent' in list(kwargs.keys()):
            ax.set_extent(kwargs['extent'])

        plt.show()

class ProfilePlot(WRFPlot):
    
    @property
    def variables(self):
        return [
            'Wind Speed',
            'Wind Direction',
            'Temperature',
            'Relative Humidity',
            'Potential Temperature',
            'Pressure',
            'Height',
        ]
        
    def _plot(self, data, units, levels, dataset, **kwargs):
        try:
            latitude, longitude = kwargs['point']
        except Exception as e:
            raise Exception('Please supply point=(lat, lon)')

        vertical = kwargs['vertical data']
        grid_reference =  ll_to_xy(dataset, latitude, longitude, as_int=True)

        # check that point is in domain
        if not 0 <= grid_reference[0] < np.shape(data)[1] or not 0 <= grid_reference[1] < np.shape(data)[2]:
            raise Exception('Point not in domain')
            return


        interpolator = Interpolator(grid_reference[1], grid_reference[0])
        interp_data = interpolator.interp(data.to_numpy())
        interp_vertical = interpolator.interp(vertical.to_numpy())

        plt.plot(interp_data, interp_vertical)
        plt.grid(True)
        plt.xlabel(f"{data.description.capitalize()} [{data.units}]")
        plt.ylabel(f"{vertical.name.capitalize()} [{vertical.units}]")

        if vertical.name == 'pressure':
            plt.gca().invert_yaxis()
            #plt.yscale('log')
        plt.show()

class CrossSectionPlot(WRFPlot):

    @property
    def variables(self):
        return [
            'Wind Speed',
            'Wind Direction',
            'Temperature',
            'Relative Humidity',
            'Potential Temperature',
            'Pressure',
            'Height',
        ]
        
    def _plot(self, data, units, levels, dataset, **kwargs):
        # Define a cross section with latitude and longitude coordinates
        try:
            vertical = kwargs['vertical data']
        except Exception as e:
            raise Exception('Please supply a vertical value, Height or Pressure')
    
        try:
            cross_start = CoordPair(lat=kwargs['start_point'][0], lon=kwargs['start_point'][1])
            cross_end = CoordPair(lat=kwargs['end_point'][0], lon=kwargs['end_point'][1])
        except Exception as e:
            raise Exception('Please supply start_point=(lat, lon), end_point=(lat_lon)')
        cross_data = vertcross(
            data,
            vertical,
            wrfin=dataset,
            start_point=cross_start,
            end_point=cross_end,
            latlon=True,
            meta=True
        )
        fig = plt.figure(figsize=(15,5))
        cart_proj = get_cartopy(data)
        ax = plt.axes()
        if type(levels) == 'NoneType':
            min_level = np.floor(np.min(np.array(data)))
            max_level = np.ceil(np.max(np.array(data)))
            levels = np.linspace(min_level, max_level, 10)

        contours = plt.contourf(
            cross_data,
            levels=levels,
            cmap='viridis'
        )
        
        cb = fig.colorbar(contours, ax=ax, label=f"{data.description.capitalize()} [{data.units}]")
        cb.ax.tick_params(labelsize=8)
        
        # Set the x-ticks to use latitude and longitude labels
        coord_pairs = to_np(cross_data.coords["xy_loc"])
        x_ticks = np.arange(coord_pairs.shape[0])
        x_labels = [pair.latlon_str() for pair in coord_pairs]
        num_ticks = x_ticks.shape[0]
        thin = [0, round(.25*num_ticks), round(.5*num_ticks), round(.75*num_ticks), num_ticks-1] # Only keeping ~5 horizontal ticks
        ax.set_xticks([x_ticks[i] for i in thin])
        ax.set_xticklabels([x_labels[i] for i in thin], rotation=45, fontsize=8)
        # Set the y-ticks to be height
        vert_vals = to_np(cross_data.coords["vertical"])
        v_ticks = np.arange(vert_vals.shape[0])
        thin = [int(x/8.) for x in v_ticks.shape] # Only keeping ~8 vertical ticks
        ax.set_yticks(v_ticks[::thin[0]])
        ax.set_yticklabels(vert_vals[::thin[0]], fontsize=8)
        
        # Set the x-axis and  y-axis labels
        plt.xlabel("Latitude, Longitude", fontsize=12)
        plt.ylabel("Height (m)", fontsize=12)
        
        # Add a title

        plt.show()
            





 

WRFBase = WRFBase('/mnt/processed-data/')
ContourPlot = ContourPlot('/mnt/processed-data/')
ProfilePlot = ProfilePlot('/mnt/processed-data/')
CrossSectionPlot = CrossSectionPlot('/mnt/processed-data/')
