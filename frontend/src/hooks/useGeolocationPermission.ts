import { useState, useCallback, useEffect } from 'react';

interface GeolocationPosition {
  latitude: number;
  longitude: number;
  accuracy: number;
  altitude?: number | null;
  altitudeAccuracy?: number | null;
  heading?: number | null;
  speed?: number | null;
  timestamp: number;
}

interface UseGeolocationPermissionReturn {
  isSupported: boolean;
  permissionState: 'prompt' | 'granted' | 'denied' | 'unknown';
  position: GeolocationPosition | null;
  error: string | null;
  requestPosition: (options?: PositionOptions) => Promise<GeolocationPosition | null>;
  watchPosition: (options?: PositionOptions) => number | null;
  clearWatch: (watchId: number) => void;
}

export function useGeolocationPermission(): UseGeolocationPermissionReturn {
  const [permissionState, setPermissionState] = useState<'prompt' | 'granted' | 'denied' | 'unknown'>('unknown');
  const [position, setPosition] = useState<GeolocationPosition | null>(null);
  const [error, setError] = useState<string | null>(null);
  const isSupported = 'geolocation' in navigator;

  useEffect(() => {
    if (!isSupported) {
      setPermissionState('denied');
      setError('Geolocation API is not supported in this browser');
      return;
    }

    // Check existing permissions
    navigator.permissions.query({ name: 'geolocation' }).then((perm) => {
      setPermissionState(perm.state);
      perm.onchange = () => setPermissionState(perm.state);
    });
  }, [isSupported]);

  const requestPosition = useCallback(async (options?: PositionOptions): Promise<GeolocationPosition | null> => {
    if (!isSupported) {
      setError('Geolocation API is not supported');
      return null;
    }

    setError(null);

    return new Promise((resolve) => {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const positionData: GeolocationPosition = {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
            altitude: pos.coords.altitude,
            altitudeAccuracy: pos.coords.altitudeAccuracy,
            heading: pos.coords.heading,
            speed: pos.coords.speed,
            timestamp: pos.timestamp,
          };
          setPosition(positionData);
          setPermissionState('granted');
          resolve(positionData);
        },
        (err) => {
          let errorMessage = '';
          switch (err.code) {
            case err.PERMISSION_DENIED:
              errorMessage = 'Permission denied for location access';
              setPermissionState('denied');
              break;
            case err.POSITION_UNAVAILABLE:
              errorMessage = 'Location information is unavailable';
              break;
            case err.TIMEOUT:
              errorMessage = 'Location request timed out';
              break;
            default:
              errorMessage = `Geolocation error: ${err.message}`;
          }
          setError(errorMessage);
          resolve(null);
        },
        options
      );
    });
  }, [isSupported]);

  const watchPosition = useCallback((options?: PositionOptions): number | null => {
    if (!isSupported) {
      setError('Geolocation API is not supported');
      return null;
    }

    setError(null);

    const id = navigator.geolocation.watchPosition(
      (pos) => {
        const positionData: GeolocationPosition = {
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy: pos.coords.accuracy,
          altitude: pos.coords.altitude,
          altitudeAccuracy: pos.coords.altitudeAccuracy,
          heading: pos.coords.heading,
          speed: pos.coords.speed,
          timestamp: pos.timestamp,
        };
        setPosition(positionData);
        setPermissionState('granted');
      },
      (err) => {
        let errorMessage = '';
        switch (err.code) {
          case err.PERMISSION_DENIED:
            errorMessage = 'Permission denied for location access';
            setPermissionState('denied');
            break;
          case err.POSITION_UNAVAILABLE:
            errorMessage = 'Location information is unavailable';
            break;
          case err.TIMEOUT:
            errorMessage = 'Location request timed out';
            break;
          default:
            errorMessage = `Geolocation error: ${err.message}`;
        }
        setError(errorMessage);
      },
      options
    );

    return id;
  }, [isSupported]);

  const clearWatch = useCallback((watchId: number) => {
    navigator.geolocation.clearWatch(watchId);
  }, []);

  return {
    isSupported,
    permissionState,
    position,
    error,
    requestPosition,
    watchPosition,
    clearWatch,
  };
}

// Helper to get city name from coordinates using reverse geocoding
export async function getCityFromCoordinates(lat: number, lon: number): Promise<string | null> {
  try {
    const response = await fetch(
      `https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lon}&zoom=10&addressdetails=1`,
      { headers: { 'User-Agent': 'FarmEZ/1.0' } }
    );
    const data = await response.json();
    return data.address?.city || data.address?.town || data.address?.village || data.address?.county || null;
  } catch {
    return null;
  }
}