from app.schemas.prescription import PrescriptionExtraction

sample_data = {
    "is_prescription": True,

    "medicines": [

        {

            "brand": "Example Medicine",

            "strength": "500 mg",

            "form": "tablet",

            "raw_pattern": "1-0-1",

            "raw_frequency": "BD",

            "food_rule": "After food",

            "duration_days": 5,

            "bounding_boxes": [

                {
                    "ymin": 100,
                    "xmin": 200,
                    "ymax": 300,
                    "xmax": 450
                }

            ]

        }

    ]

}


prescription = PrescriptionExtraction.model_validate(
    sample_data
)


print(
    prescription.model_dump_json(indent=4)
)