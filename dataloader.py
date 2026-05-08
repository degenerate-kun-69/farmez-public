"""
Data Loader Module for Agricultural Advisory System
====================================================
This module handles all data loading operations including:
- Loading fertilizer dataset from CSV
- Simulating sensor readings
- Finding optimal fertilizer recommendations
- Managing dataset updates
"""

import csv
import pandas as pd
import numpy as np
import time
import random
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from pathlib import Path


class FertilizerDataset:
    """
    Manages the fertilizer optimization dataset.
    Loads CSV data with environmental conditions and fertilizer recommendations.
    
    CSV Structure:
    - Temperature (°C)
    - Humidity (%)
    - Moisture (%)
    - Soil Type (Sandy, Loamy, Black, Red, Clayey)
    - Crop Type (Maize, Wheat, Paddy, Cotton, etc.)
    - Nitrogen (kg/hectare)
    - Potassium (kg/hectare)
    - Phosphorous (kg/hectare)
    - Fertilizer Name (Urea, DAP, 14-35-14, etc.)
    """
    
    def __init__(self, dataset_path: str, update_interval: int = 900):
        """
        Initialize the dataset loader.
        
        Args:
            dataset_path: Path to the CSV file
            update_interval: Time in seconds between dataset reloads (default: 15 minutes)
        """
        self.dataset_path = Path(dataset_path)
        self.update_interval = update_interval
        self.df = None
        self.last_update = None
        self.load_dataset()
    
    def load_dataset(self):
        """Load or reload the dataset from CSV file."""
        try:
            if not self.dataset_path.exists():
                raise FileNotFoundError(f"Dataset not found at {self.dataset_path}")
            
            # Load CSV with proper column names (fix typo in original CSV)
            self.df = pd.read_csv(self.dataset_path)
            
            # Rename column with typo
            if 'Temparature' in self.df.columns:
                self.df.rename(columns={'Temparature': 'Temperature'}, inplace=True)
            
            # Validate required columns
            required_cols = ['Temperature', 'Humidity', 'Moisture', 'Soil Type', 
                           'Crop Type', 'Nitrogen', 'Potassium', 'Phosphorous', 
                           'Fertilizer Name']
            missing = set(required_cols) - set(self.df.columns)
            if missing:
                raise ValueError(f"Missing required columns: {missing}")
            
            self.last_update = time.time()
            print(f"✓ Dataset loaded successfully: {len(self.df)} records")
            print(f"  - Soil types: {self.df['Soil Type'].nunique()}")
            print(f"  - Crop types: {self.df['Crop Type'].nunique()}")
            print(f"  - Fertilizers: {self.df['Fertilizer Name'].nunique()}")
            
        except Exception as e:
            print(f"✗ Error loading dataset: {e}")
            # Create empty dataframe with proper structure
            self.df = pd.DataFrame(columns=[
                'Temperature', 'Humidity', 'Moisture', 'Soil Type', 
                'Crop Type', 'Nitrogen', 'Potassium', 'Phosphorous', 
                'Fertilizer Name'
            ])
    
    def should_update(self) -> bool:
        """Check if dataset needs updating based on update interval."""
        if self.last_update is None:
            return True
        return (time.time() - self.last_update) > self.update_interval
    
    def get_recommendation(self, temperature: float, humidity: float, 
                          moisture: float, soil_type: str, 
                          crop_type: str) -> Optional[Dict[str, Any]]:
        """
        Find the best fertilizer recommendation based on current conditions.
        Uses nearest neighbor approach to find most similar conditions in dataset.
        
        Args:
            temperature: Current temperature in °C
            humidity: Current humidity in %
            moisture: Current soil moisture in %
            soil_type: Type of soil (Sandy, Loamy, Black, Red, Clayey)
            crop_type: Type of crop being grown
        
        Returns:
            Dictionary with fertilizer recommendation or None if not found
        """
        if self.df is None or len(self.df) == 0:
            return None
        
        try:
            # Filter by soil type and crop type if they match
            filtered = self.df.copy()
            
            # Try exact match first
            exact_match = filtered[
                (filtered['Soil Type'].str.lower() == soil_type.lower()) &
                (filtered['Crop Type'].str.lower() == crop_type.lower())
            ]
            
            if len(exact_match) > 0:
                search_df = exact_match
            else:
                # Fallback to crop type only
                crop_match = filtered[filtered['Crop Type'].str.lower() == crop_type.lower()]
                if len(crop_match) > 0:
                    search_df = crop_match
                else:
                    search_df = filtered
            
            # Calculate distance based on environmental parameters
            search_df = search_df.copy()
            search_df['distance'] = (
                ((search_df['Temperature'] - temperature) / 10) ** 2 +
                ((search_df['Humidity'] - humidity) / 20) ** 2 +
                ((search_df['Moisture'] - moisture) / 20) ** 2
            )
            
            # Get the closest match
            best_match = search_df.loc[search_df['distance'].idxmin()]
            
            return {
                'fertilizer_name': best_match['Fertilizer Name'],
                'nitrogen': float(best_match['Nitrogen']),
                'phosphorous': float(best_match['Phosphorous']),
                'potassium': float(best_match['Potassium']),
                'soil_type': best_match['Soil Type'],
                'crop_type': best_match['Crop Type'],
                'reference_temperature': float(best_match['Temperature']),
                'reference_humidity': float(best_match['Humidity']),
                'reference_moisture': float(best_match['Moisture']),
                'match_quality': 'exact' if len(exact_match) > 0 else 'approximate'
            }
            
        except Exception as e:
            print(f"✗ Error getting recommendation: {e}")
            return None
    
    def get_all_crops(self) -> List[str]:
        """Get list of all unique crop types in dataset."""
        if self.df is None or len(self.df) == 0:
            return []
        return sorted(self.df['Crop Type'].unique().tolist())
    
    def get_all_soil_types(self) -> List[str]:
        """Get list of all unique soil types in dataset."""
        if self.df is None or len(self.df) == 0:
            return []
        return sorted(self.df['Soil Type'].unique().tolist())
    
    def get_all_fertilizers(self) -> List[str]:
        """Get list of all unique fertilizer names in dataset."""
        if self.df is None or len(self.df) == 0:
            return []
        return sorted(self.df['Fertilizer Name'].unique().tolist())
    
    def get_crop_statistics(self, crop_type: str) -> Optional[Dict[str, Any]]:
        """
        Get statistics for a specific crop type.
        
        Args:
            crop_type: Name of the crop
            
        Returns:
            Dictionary with statistics or None
        """
        if self.df is None or len(self.df) == 0:
            return None
        crop_data = self.df[self.df['Crop Type'].str.lower() == crop_type.lower()]
        if len(crop_data) == 0:
            return None
        return {
            'crop_type': crop_type,
            'sample_count': len(crop_data),
            'temperature_range': {
                'min': float(crop_data['Temperature'].min()),
                'max': float(crop_data['Temperature'].max()),
                'avg': float(crop_data['Temperature'].mean())
            },
            'humidity_range': {
                'min': float(crop_data['Humidity'].min()),
                'max': float(crop_data['Humidity'].max()),
                'avg': float(crop_data['Humidity'].mean())
            },
            'moisture_range': {
                'min': float(crop_data['Moisture'].min()),
                'max': float(crop_data['Moisture'].max()),
                'avg': float(crop_data['Moisture'].mean())
            },
            'common_fertilizers': crop_data['Fertilizer Name'].value_counts().head(3).to_dict(),
            'soil_types': crop_data['Soil Type'].unique().tolist()
        }
class Sensor:
    """
    Reads sensor data from per-sensor CSV files in /sensor.
    Each CSV is expected to have rows like: timestamp,value
    """

    def __init__(self, dataset: FertilizerDataset, sensor_dir: Optional[Path] = None):
        """
        Initialize the sensor with reference to dataset.

        Args:
            dataset: FertilizerDataset instance for data source
            sensor_dir: Optional path to the sensor CSV directory
        """
        self.dataset = dataset
        self.sensor_dir = sensor_dir or (Path(__file__).resolve().parent / "sensor")
        self.expected_columns = ["soil_moisture", "soil_temp", "npk", "soil_pH"]
        self.optional_columns = ["humidity"]
        self.current_reading = {}
        self.last_reading_time = {}
        self.reading_interval = 60  # Minimum 60 seconds between readings
        self.manual_inputs = {}
        self.current_user_id = None

    def set_user_context(self, user_id: Optional[str]) -> None:
        self.current_user_id = user_id

    def _discover_expected_columns(self) -> List[str]:
        if not self.sensor_dir.exists():
            return []
        return sorted([p.stem for p in self.sensor_dir.glob("*.csv")])

    def _resolve_csv_path(self, column: str) -> Path:
        if not self.sensor_dir.exists():
            return self.sensor_dir / f"{column}.csv"
        exact = self.sensor_dir / f"{column}.csv"
        if exact.exists():
            return exact
        target = column.lower()
        for candidate in self.sensor_dir.glob("*.csv"):
            if candidate.stem.lower() == target:
                return candidate
        return exact

    def _read_latest_csv_value(self, csv_path: Path) -> Optional[float]:
        try:
            with csv_path.open("r", encoding="utf-8") as f:
                reader = list(csv.reader(f))
            if not reader:
                return None
            last_row = None
            for row in reader:
                if row and any(cell.strip() for cell in row):
                    last_row = row
            if not last_row:
                return None
            value = last_row[-1]
            return float(value)
        except Exception:
            return None

    def _parse_timestamp(self, raw_value: str) -> Optional[datetime]:
        if not raw_value:
            return None
        try:
            return datetime.fromisoformat(raw_value)
        except ValueError:
            pass
        try:
            return datetime.strptime(raw_value, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    def _read_latest_npk(self, csv_path: Path) -> Optional[Dict[str, Any]]:
        try:
            with csv_path.open("r", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            if not rows:
                return None
            last_row = None
            for row in rows:
                if row and any(cell.strip() for cell in row):
                    last_row = row
            if not last_row or len(last_row) < 4:
                return None
            timestamp_raw = last_row[0].strip()
            ts = self._parse_timestamp(timestamp_raw)
            return {
                "timestamp": timestamp_raw,
                "datetime": ts,
                "nitrogen": float(last_row[1]),
                "phosphorus": float(last_row[2]),
                "potassium": float(last_row[3]),
            }
        except Exception:
            return None

    def submit_manual_input(self, user_id: str, values: Dict[str, Any]) -> None:
        if not user_id:
            return
        cleaned = {k: values[k] for k in values if values[k] is not None}
        if not cleaned:
            return
        existing = self.manual_inputs.get(user_id, {})
        existing.update(cleaned)
        self.manual_inputs[user_id] = existing

    def _load_user_profile(self, user_id: Optional[str]) -> Dict[str, Any]:
        if not user_id:
            return {}
        try:
            from auth import get_latest_user_event
        except Exception:
            return {}
        latest = get_latest_user_event(user_id)
        return latest or {}

    def get_reading(self, force_new: bool = False, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get current sensor reading.
        Returns cached reading if recent, otherwise reads from sensor CSVs.
        """
        active_user = user_id or self.current_user_id or "anonymous"
        if not force_new:
            cached = self.current_reading.get(active_user)
            last_time = self.last_reading_time.get(active_user)
            if cached is not None and last_time is not None:
                elapsed = time.time() - last_time
                if elapsed < self.reading_interval:
                    return cached

        sensor_values = {}
        missing = []
        npk_payload = None
        npk_stale = False
        npk_last_timestamp = None
        for col in self.expected_columns:
            csv_path = self._resolve_csv_path(col)
            if not csv_path.exists():
                missing.append(col)
                continue
            if col == "npk":
                npk_payload = self._read_latest_npk(csv_path)
                if npk_payload is None:
                    missing.append(col)
                    continue
                npk_last_timestamp = npk_payload.get("timestamp")
                npk_datetime = npk_payload.get("datetime")
                if npk_datetime is None:
                    missing.append(col)
                    npk_stale = True
                else:
                    npk_stale = (datetime.now() - npk_datetime) >= timedelta(hours=6)
                    if npk_stale:
                        missing.append(col)
                sensor_values[col] = {
                    "nitrogen": npk_payload["nitrogen"],
                    "phosphorus": npk_payload["phosphorus"],
                    "potassium": npk_payload["potassium"],
                }
                continue

            value = self._read_latest_csv_value(csv_path)
            if value is None:
                missing.append(col)
                continue
            sensor_values[col] = value

        for col in self.optional_columns:
            csv_path = self._resolve_csv_path(col)
            if not csv_path.exists():
                continue
            value = self._read_latest_csv_value(csv_path)
            if value is None:
                continue
            sensor_values[col] = value

        manual_for_user = self.manual_inputs.get(active_user, {})
        for col in list(missing):
            if col in manual_for_user:
                sensor_values[col] = manual_for_user[col]
                missing.remove(col)

        profile = self._load_user_profile(active_user)
        crop_name = profile.get("crop_name")
        soil_type = profile.get("soil_type")

        reading = {
            "timestamp": datetime.now().isoformat(),
            "sensor_values": sensor_values,
            "expected_columns": self.expected_columns,
            "missing_fields": missing,
            "requires_manual_input": len(missing) > 0,
            "soil_type": soil_type,
            "crop_type": crop_name,
            "sensor_status": "missing_inputs" if missing else "active",
            "battery_level": 100,
            "npk": sensor_values.get("npk"),
            "npk_requires_manual_input": "npk" in missing,
            "npk_last_timestamp": npk_last_timestamp,
            "npk_warning": "Sensor not working, please check" if npk_stale else None,
        }

        if "soil_temp" in sensor_values:
            reading["temperature"] = float(sensor_values["soil_temp"])
        if "soil_moisture" in sensor_values:
            reading["moisture"] = float(sensor_values["soil_moisture"])
        if "humidity" in sensor_values:
            reading["humidity"] = float(sensor_values["humidity"])

        self.current_reading[active_user] = reading
        self.last_reading_time[active_user] = time.time()
        return reading
    def get_formatted_reading(self) -> str:
        """
        Get sensor reading formatted as human-readable string.
        
        Returns:
            Formatted string with all sensor data
        """
        reading = self.get_reading()
        
        return f"""Current Sensor Readings:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📅 Timestamp: {reading['timestamp']}
🌡️  Temperature: {reading['temperature']:.1f}°C
💧 Humidity: {reading['humidity']:.1f}%
🌊 Soil Moisture: {reading['moisture']:.1f}%
🏜️  Soil Type: {reading['soil_type']}
🌾 Crop Type: {reading['crop_type']}
🔋 Sensor Battery: {reading['battery_level']}%
📡 Status: {reading['sensor_status'].upper()}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
    def simulate_sensor_drift(self, drift_amount: float = 0.5):
        """
        Simulate gradual sensor drift (aging/calibration issues).
        
        Args:
            drift_amount: Amount of drift to apply
        """
        if self.current_reading is not None:
            self.current_reading['temperature'] += random.uniform(-drift_amount, drift_amount)
            self.current_reading['humidity'] += random.uniform(-drift_amount, drift_amount)
            self.current_reading['moisture'] += random.uniform(-drift_amount, drift_amount)
            print(f"⚠️  Sensor drift simulated (±{drift_amount})")

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def load_npk_composition(npk_json_path: str = "data/fertilizer_npk_values.json") -> Dict[str, Dict[str, float]]:
    """
    Load NPK composition data for fertilizers from JSON file.
    
    Args:
        npk_json_path: Path to JSON file with NPK compositions
        
    Returns:
        Dictionary mapping fertilizer names to their NPK ratios
    """
    import json
    try:
        with open(npk_json_path, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"✗ Error loading NPK composition data: {e}")
        return {}


def get_weather_info_from_sensor(sensor: Sensor) -> str:
    """
    Get weather information from sensor in formatted string.
    Helper function for LangChain tools.
    
    Args:
        sensor: Sensor instance
        
    Returns:
        Formatted weather information string
    """
    reading = sensor.get_reading()
    
    temperature = reading.get('temperature')
    humidity = reading.get('humidity')
    moisture = reading.get('moisture')

    temp_text = f"{temperature:.1f}°C" if isinstance(temperature, (int, float)) else "--"
    hum_text = f"{humidity:.1f}%" if isinstance(humidity, (int, float)) else "--"
    mois_text = f"{moisture:.1f}%" if isinstance(moisture, (int, float)) else "--"

    return f"""Current Environmental Conditions:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 Real-time Sensor Data
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🌡️  Temperature: {temp_text}
💧 Humidity: {hum_text}
🌊 Soil Moisture: {mois_text}
🏜️  Soil Type: {reading['soil_type']}
🌾 Current Crop: {reading['crop_type']}

⏰ Last Updated: {reading['timestamp']}
📡 Sensor Status: {reading['sensor_status'].upper()}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Note: Readings are updated every minute from field sensors.
"""


def get_fertilizer_recommendation_from_data(
    sensor: Sensor, 
    dataset: FertilizerDataset,
    npk_data: Optional[Dict] = None
) -> str:
    """
    Get fertilizer recommendation based on current sensor readings.
    
    Args:
        sensor: Sensor instance with current readings
        dataset: FertilizerDataset instance for recommendations
        npk_data: Optional NPK composition data
        
    Returns:
        Formatted recommendation string
    """
    reading = sensor.get_reading()

    temperature = reading.get('temperature')
    humidity = reading.get('humidity')
    moisture = reading.get('moisture')

    if not isinstance(temperature, (int, float)) or not isinstance(humidity, (int, float)) or not isinstance(moisture, (int, float)):
        return "⚠️  Unable to generate recommendation. Missing temperature, humidity, or moisture readings."
    
    recommendation = dataset.get_recommendation(
        temperature=float(temperature),
        humidity=float(humidity),
        moisture=float(moisture),
        soil_type=reading['soil_type'],
        crop_type=reading['crop_type']
    )
    
    if recommendation is None:
        return "⚠️  Unable to generate recommendation. Please check sensor data."
    
    # Get NPK composition if available
    npk_info = ""
    if npk_data and recommendation['fertilizer_name'] in npk_data:
        composition = npk_data[recommendation['fertilizer_name']]
        npk_info = f"""
NPK Composition of {recommendation['fertilizer_name']}:
• Nitrogen (N): {composition['nitrogen_percent']:.1f}%
• Phosphorous (P₂O₅): {composition['phosphorous_percent']:.1f}%
• Potassium (K₂O): {composition['potassium_percent']:.1f}%
"""
    
    return f"""Fertilizer Recommendation Based on Current Conditions:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🌾 Crop: {recommendation['crop_type']}
🏜️  Soil: {recommendation['soil_type']}

✅ RECOMMENDED FERTILIZER: {recommendation['fertilizer_name']}

📊 Application Rates (per hectare):
• Nitrogen (N): {recommendation['nitrogen']:.0f} kg/ha
• Phosphorous (P): {recommendation['phosphorous']:.0f} kg/ha
• Potassium (K): {recommendation['potassium']:.0f} kg/ha
{npk_info}
📍 Match Quality: {recommendation['match_quality'].upper()}

⚠️  IMPORTANT NOTES:
1. Apply during early morning (6-8 AM) or late evening (4-6 PM)
2. Ensure adequate soil moisture before application
3. Avoid application before heavy rainfall
4. Split application recommended for nitrogen-heavy fertilizers
5. Maintain 10m buffer from water bodies
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Reference Conditions (from historical data):
• Temperature: {recommendation['reference_temperature']:.1f}°C
• Humidity: {recommendation['reference_humidity']:.1f}%
• Moisture: {recommendation['reference_moisture']:.1f}%
"""
# ============================================================================
# TESTING
# ============================================================================

if __name__ == "__main__":
    print("Testing DataLoader Module")
    print("=" * 60)
    # Test FertilizerDataset
    print("\n1. Loading Dataset...")
    dataset = FertilizerDataset("data/fertilizer_dataset.csv")
    print("\n2. Available Crops:")
    print(dataset.get_all_crops())
    print("\n3. Available Soil Types:")
    print(dataset.get_all_soil_types())
    print("\n4. Available Fertilizers:")
    print(dataset.get_all_fertilizers())
    # Test Sensor
    print("\n5. Initializing Sensor...")
    sensor = Sensor(dataset)
    print("\n6. Getting Sensor Reading:")
    reading = sensor.get_reading()
    print(sensor.get_formatted_reading())
    # Test Recommendation
    print("\n7. Getting Fertilizer Recommendation:")
    recommendation = dataset.get_recommendation(
        temperature=reading['temperature'],
        humidity=reading['humidity'],
        moisture=reading['moisture'],
        soil_type=reading['soil_type'],
        crop_type=reading['crop_type']
    )
    if recommendation:
        print(f"Recommended: {recommendation['fertilizer_name']}")
        print(f"N-P-K: {recommendation['nitrogen']}-{recommendation['phosphorous']}-{recommendation['potassium']}")
    print("\n8. Getting Crop Statistics (Wheat):")
    stats = dataset.get_crop_statistics("Wheat")
    if stats:
        print(f"Temperature range: {stats['temperature_range']}")
        print(f"Common fertilizers: {stats['common_fertilizers']}")
    print("\n" + "=" * 60)
    print("✓ All tests completed!")