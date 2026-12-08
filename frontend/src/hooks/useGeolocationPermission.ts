import { useState, useCallback, useEffect } from 'react';

export interface GeolocationCoords {
  latitude: number;
  longitude: number;
  accuracy: number;
  timestamp: number;
}

export interface WeatherAutofillResult {
  latitude: number;
  longitude: number;
  city: string | null;
  temperature: number | null;
  humidity: number | null;
  moisture: number | null;
  rainfall_24h: number | null;
  wind_speed: number | null;
}

export function useGeolocationPermission() {
  const isSupported = typeof navigator !== 'undefined' && 'geolocation' in navigator;
  const [permissionState, setPermissionState] = useState<'prompt' | 'granted' | 'denied' | 'unknown'>(
    isSupported ? 'unknown' : 'denied'
  );
  const [position, setPosition] = useState<GeolocationCoords | null>(null);
  const [error, setError] = useState<string | null>(
    isSupported ? null : 'Geolocation API is not supported in this browser.'
  );
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!isSupported || !('permissions' in navigator)) return;
    navigator.permissions
      .query({ name: 'geolocation' })
      .then((perm) => {
        setPermissionState(perm.state);
        perm.onchange = () => setPermissionState(perm.state);
      })
      .catch(() => {
        // Ignore if Permissions API rejects
      });
  }, [isSupported]);

  const requestPositionAndAutofill = useCallback(async (): Promise<WeatherAutofillResult | null> => {
    if (!isSupported) {
      setError('Geolocation API is not supported in this browser.');
      return null;
    }

    setIsLoading(true);
    setError(null);

    const coords = await new Promise<GeolocationCoords | null>((resolve) => {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const data: GeolocationCoords = {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
            timestamp: pos.timestamp,
          };
          setPosition(data);
          setPermissionState('granted');
          resolve(data);
        },
        (err) => {
          let message = 'Failed to access location.';
          if (err.code === err.PERMISSION_DENIED) {
            message = 'Location permission denied. You can enter weather/location manually.';
            setPermissionState('denied');
          } else if (err.code === err.POSITION_UNAVAILABLE) {
            message = 'Location information is unavailable.';
          } else if (err.code === err.TIMEOUT) {
            message = 'Location request timed out.';
          }
          setError(message);
          resolve(null);
        },
        { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
      );
    });

    if (!coords) {
      setIsLoading(false);
      return null;
    }

    try {
      const weatherUrl =
        `https://api.open-meteo.com/v1/forecast` +
        `?latitude=${encodeURIComponent(coords.latitude)}` +
        `&longitude=${encodeURIComponent(coords.longitude)}` +
        `&current=temperature_2m,relative_humidity_2m,wind_speed_10m,rain` +
        `&hourly=soil_temperature_0cm,soil_moisture_0_7cm` +
        `&daily=precipitation_sum&forecast_days=1&timezone=auto`;

      const geocodeUrl =
        `https://nominatim.openstreetmap.org/reverse?format=json` +
        `&lat=${encodeURIComponent(coords.latitude)}` +
        `&lon=${encodeURIComponent(coords.longitude)}&zoom=10&addressdetails=1`;

      const [weatherRes, geoRes] = await Promise.all([
        fetch(weatherUrl),
        fetch(geocodeUrl, { headers: { Accept: 'application/json' } }).catch(() => null),
      ]);

      const weatherData = weatherRes.ok ? await weatherRes.json() : null;
      const geoData = geoRes && geoRes.ok ? await geoRes.json().catch(() => null) : null;

      const current = weatherData?.current || {};
      const hourly = weatherData?.hourly || {};
      const daily = weatherData?.daily || {};

      const hourlySoilMoisture = Array.isArray(hourly.soil_moisture_0_7cm)
        ? hourly.soil_moisture_0_7cm[0]
        : null;
      const dailyRain = Array.isArray(daily.precipitation_sum)
        ? daily.precipitation_sum[0]
        : null;

      const city: string | null =
        geoData?.address?.city ||
        geoData?.address?.town ||
        geoData?.address?.village ||
        geoData?.address?.county ||
        null;

      const result: WeatherAutofillResult = {
        latitude: coords.latitude,
        longitude: coords.longitude,
        city,
        temperature: typeof current.temperature_2m === 'number' ? current.temperature_2m : null,
        humidity: typeof current.relative_humidity_2m === 'number' ? current.relative_humidity_2m : null,
        moisture: typeof hourlySoilMoisture === 'number' ? Number((hourlySoilMoisture * 100).toFixed(1)) : null,
        rainfall_24h: typeof dailyRain === 'number' ? dailyRain : typeof current.rain === 'number' ? current.rain : null,
        wind_speed: typeof current.wind_speed_10m === 'number' ? current.wind_speed_10m : null,
      };

      setIsLoading(false);
      return result;
    } catch {
      setError('Location granted, but weather API autofill failed.');
      setIsLoading(false);
      return null;
    }
  }, [isSupported]);

  return {
    isSupported,
    permissionState,
    position,
    error,
    isLoading,
    requestPositionAndAutofill,
  };
}
