"""
Data Loader Module for Agricultural Advisory System
====================================================
This module handles all data loading operations including:
- Loading fertilizer dataset from CSV
- Simulating sensor readings
- Finding optimal fertilizer recommendations
- Managing dataset updates
"""

import pandas as pd
import numpy as np
import time
import random
from datetime import datetime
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
    Simulates sensor readings for agricultural monitoring.
    In production, this would interface with real IoT sensors.
    For now, it randomly selects data from the CSV dataset.
    """
    
    def __init__(self, dataset: FertilizerDataset):
        """
        Initialize the sensor with reference to dataset.
        
        Args:
            dataset: FertilizerDataset instance for data source
        """
        self.dataset = dataset
        self.current_reading = None
        self.last_reading_time = None
        self.reading_interval = 60  # Minimum 60 seconds between readings
        
    def get_reading(self, force_new: bool = False) -> Dict[str, Any]:
        """
        Get current sensor reading.
        Returns cached reading if recent, otherwise generates new one.
        
        Args:
            force_new: Force a new reading even if cached one is recent
            
        Returns:
            Dictionary with current sensor data
        """
        # Check if we need a new reading
        if (not force_new and 
            self.current_reading is not None and 
            self.last_reading_time is not None):
            
            elapsed = time.time() - self.last_reading_time
            if elapsed < self.reading_interval:
                return self.current_reading
        
        # Generate new reading from random CSV row
        if self.dataset.df is None or len(self.dataset.df) == 0:
            return self._generate_mock_reading()
        
        # Select random row from dataset
        random_row = self.dataset.df.sample(n=1).iloc[0]
        
        # Add some realistic noise to sensor readings
        temp_noise = random.uniform(-1.0, 1.0)
        humidity_noise = random.uniform(-2.0, 2.0)
        moisture_noise = random.uniform(-2.0, 2.0)
        
        self.current_reading = {
            'timestamp': datetime.now().isoformat(),
            'temperature': float(random_row['Temperature']) + temp_noise,
            'humidity': float(random_row['Humidity']) + humidity_noise,
            'moisture': float(random_row['Moisture']) + moisture_noise,
            'soil_type': random_row['Soil Type'],
            'crop_type': random_row['Crop Type'],
            'expected_fertilizer': random_row['Fertilizer Name'],  # For validation
            'sensor_status': 'active',
            'battery_level': random.randint(60, 100)  # Simulate battery
        }
        
        self.last_reading_time = time.time()
        return self.current_reading
    
    def _generate_mock_reading(self) -> Dict[str, Any]:
        """Generate mock reading when dataset is not available."""
        return {
            'timestamp': datetime.now().isoformat(),
            'temperature': random.uniform(20.0, 38.0),
            'humidity': random.uniform(40.0, 75.0),
            'moisture': random.uniform(20.0, 70.0),
            'soil_type': random.choice(['Sandy', 'Loamy', 'Black', 'Red', 'Clayey']),
            'crop_type': random.choice(['Wheat', 'Rice', 'Maize', 'Cotton']),
            'expected_fertilizer': 'Unknown',
            'sensor_status': 'active',
            'battery_level': 85
        }
    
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
    
    return f"""Current Environmental Conditions:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 Real-time Sensor Data
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🌡️  Temperature: {reading['temperature']:.1f}°C
💧 Humidity: {reading['humidity']:.1f}%
🌊 Soil Moisture: {reading['moisture']:.1f}%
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
    
    recommendation = dataset.get_recommendation(
        temperature=reading['temperature'],
        humidity=reading['humidity'],
        moisture=reading['moisture'],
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
