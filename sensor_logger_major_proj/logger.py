import serial
import csv
from datetime import datetime

# Change COM port accordingly
ser = serial.Serial('COM3', 9600)

print("Logging started...")

while True:
    line = ser.readline().decode().strip()

    if line:
        print(line)

        try:
            parts = line.split(',')

            moisture = float(parts[0].split(':')[1])
            temp = float(parts[1].split(':')[1])

            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            #for moisture data - mode (append)
            with open('soil_moisture.csv', 'a', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([timestamp, moisture])

            #for temperature data - mode (append)
            with open('soil_temp.csv', 'a', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([timestamp, temp])

        except:
            print("Error parsing data")