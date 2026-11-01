-- Temporary sample cars for trying out the pages.
-- Replace with Zeeshan's seed data (car inventory story) when it is ready.
INSERT INTO cars (make, model, car_type, seats, transmission, price_per_day_cents, plate, status, features) VALUES
 ('Toyota', 'RAV4',     'SUV',     5, 'Automatic', 7200,  'DRV-101', 'available',   'Air conditioning, Bluetooth, Unlimited kilometres'),
 ('Honda',  'CR-V',     'SUV',     5, 'Automatic', 6800,  'DRV-102', 'available',   'Air conditioning, Apple CarPlay'),
 ('Kia',    'Sportage', 'SUV',     5, 'Automatic', 6100,  'DRV-103', 'available',   'Air conditioning, Backup camera'),
 ('Ford',   'Escape',   'SUV',     5, 'Automatic', 6600,  'DRV-104', 'unavailable', 'Air conditioning'),
 ('Honda',  'Civic',    'Sedan',   5, 'Automatic', 4500,  'DRV-201', 'available',   'Air conditioning, Bluetooth'),
 ('Toyota', 'Corolla',  'Sedan',   5, 'Automatic', 4300,  'DRV-202', 'available',   'Air conditioning, Lane assist'),
 ('Kia',    'Soul',     'Compact', 5, 'Automatic', 3900,  'DRV-301', 'available',   'Air conditioning'),
 ('Chrysler','Pacifica','Minivan', 7, 'Automatic', 8900,  'DRV-401', 'available',   'Air conditioning, Sliding doors, 7 seats'),
 ('BMW',    '3 Series', 'Luxury',  5, 'Automatic', 12900, 'DRV-501', 'available',   'Leather seats, Navigation');
